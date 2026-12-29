"""Indicator repository"""

from datetime import datetime, timezone
from typing import Optional
from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.constants import DEFAULT_MODIFIED_SINCE
from app.models.indicator import Indicator
from app.utils.async_wrapper import AsyncWrapper
from app.utils.db_utils import OptimisticLockingValidator

# Load queries with configurable driver
_queries = aiosql.from_path("app/queries/indicator.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class IndicatorRepository:
    """Repository for Indicator aggregate with optimistic concurrency control"""

    async def get_by_id(self, conn, indicator_id: UUID) -> Optional[Indicator]:
        """Get indicator by ID"""
        row = await queries.get_by_id(conn, id=indicator_id)
        return Indicator(**dict(row)) if row else None

    async def get_all(self, conn, modified_since: datetime = DEFAULT_MODIFIED_SINCE) -> list[tuple[UUID, Indicator]]:
        """
        Get all indicators, optionally filtered by modification date.

        Returns:
            (plant_id, indicator) pairs, so the caller can filter by accessible plants without extra queries
        """
        rows = [row async for row in queries.get_all_indicators(conn, modified_since=modified_since)]
        return [(row["plant_id"], Indicator(**dict(row))) for row in rows]

    async def get_by_plant_id(
        self, conn, plant_id: UUID, modified_since: datetime = DEFAULT_MODIFIED_SINCE
    ) -> list[Indicator]:
        """Get all indicators for plant, optionally filtered by modification date"""
        return [
            Indicator(**dict(row))
            async for row in queries.get_indicators_by_plant_id(conn, plant_id=plant_id, modified_since=modified_since)
        ]

    async def get_by_equipment_id(self, conn, equipment_id: UUID) -> list[Indicator]:
        """Get all indicators ever installed on equipment, newest first"""
        return [
            Indicator(**dict(row))
            async for row in queries.get_indicators_by_equipment_id(conn, equipment_id=equipment_id)
        ]

    async def save(self, conn, indicator: Indicator, force: bool = False) -> Indicator:
        """
        Save indicator with optimistic concurrency control. Must be called within transaction.

        Args:
            conn: Database connection
            indicator: Indicator data to save
            force: If True, ignore server_modified_at

        Raises:
            ValueError: If equipment_id or indicator_type of an existing indicator is changed
            ConcurrentModificationError: If concurrent modification detected (force=False)
        """
        current = await self.get_by_id(conn, indicator.id)

        if current:
            # Checks refer to the indicator, so changing these would rewrite the history of the equipment
            for field in ("equipment_id", "indicator_type"):
                if getattr(indicator, field) != getattr(current, field):
                    raise ValueError(f"Cannot change {field} of indicator {indicator.id}")

            if not (force or settings.disable_optimistic_locking):
                OptimisticLockingValidator.validate_object(server_obj=current, client_obj=indicator)

        await queries.upsert_indicator(
            conn,
            id=indicator.id,
            equipment_id=indicator.equipment_id,
            indicator_type=indicator.indicator_type.value,
            qr_code=indicator.qr_code,
            installed_at=indicator.installed_at,
            installed_by_inspector_id=indicator.installed_by_inspector_id,
            removed_at=indicator.removed_at,
            removed_by_inspector_id=indicator.removed_by_inspector_id,
            is_deleted=indicator.is_deleted,
            server_modified_at=datetime.now(timezone.utc),
        )

        result = await self.get_by_id(conn, indicator.id)
        if result is None:
            raise ValueError(f"Indicator {indicator.id} not found after save")
        return result
