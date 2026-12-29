"""Indicator inspection repository"""

from datetime import datetime, timezone
from typing import Optional, Sequence
from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.constants import DEFAULT_MODIFIED_SINCE
from app.models.indicator_inspection import (
    IndicatorInspection,
    IndicatorInspectionImageLink,
    IndicatorInspectionListItem,
)
from app.utils.async_wrapper import AsyncWrapper
from app.utils.db_utils import OptimisticLockingValidator

# Load queries with configurable driver
_queries = aiosql.from_path("app/queries/indicator_inspection.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class IndicatorInspectionRepository:
    """Repository for IndicatorInspection aggregate with image link synchronization
    and optimistic concurrency control"""

    def _build_aggregates(self, inspection_rows: list, image_link_rows: list) -> list[IndicatorInspection]:
        """Build aggregates from separate row lists (link rows must have indicator_inspection_id)"""
        links_by_inspection: dict[UUID, list[IndicatorInspectionImageLink]] = {}
        for row in image_link_rows:
            links_by_inspection.setdefault(row["indicator_inspection_id"], []).append(
                IndicatorInspectionImageLink(image_id=row["image_id"], is_deleted=row["is_deleted"])
            )

        return [
            IndicatorInspection(**dict(row), image_links=links_by_inspection.get(row["id"], []))
            for row in inspection_rows
        ]

    async def get_by_id(self, conn, inspection_id: UUID) -> Optional[IndicatorInspection]:
        """Get indicator inspection by ID with image links (including logically deleted ones)"""
        inspection_row = await queries.get_by_id(conn, id=inspection_id)
        if not inspection_row:
            return None

        link_rows = [
            row
            async for row in queries.get_indicator_inspection_image_links(conn, indicator_inspection_id=inspection_id)
        ]
        return self._build_aggregates([inspection_row], link_rows)[0]

    async def get_all(
        self, conn, modified_since: datetime = DEFAULT_MODIFIED_SINCE
    ) -> list[tuple[UUID, IndicatorInspectionListItem]]:
        """
        Get all indicator inspections as lightweight items, optionally filtered by modification date.

        Returns:
            (plant_id, item) pairs, so the caller can filter by accessible plants without extra queries
        """
        rows = [row async for row in queries.get_all_indicator_inspections(conn, modified_since=modified_since)]
        return [(row["plant_id"], IndicatorInspectionListItem(**dict(row))) for row in rows]

    async def get_by_plant_id(
        self, conn, plant_id: UUID, modified_since: datetime = DEFAULT_MODIFIED_SINCE
    ) -> list[IndicatorInspection]:
        """Get all indicator inspections for plant (full aggregates) - uses batch queries for efficiency"""
        inspection_rows = [
            row
            async for row in queries.get_indicator_inspections_by_plant_id(
                conn, plant_id=plant_id, modified_since=modified_since
            )
        ]
        if not inspection_rows:
            return []

        link_rows = [
            row
            async for row in queries.get_indicator_inspection_image_links_by_plant(
                conn, plant_id=plant_id, modified_since=modified_since
            )
        ]
        return self._build_aggregates(inspection_rows, link_rows)

    async def get_by_equipment_id(self, conn, equipment_id: UUID) -> list[IndicatorInspection]:
        """Get inspections of all indicators ever installed on equipment (full aggregates), newest first"""
        inspection_rows = [
            row async for row in queries.get_indicator_inspections_by_equipment_id(conn, equipment_id=equipment_id)
        ]
        if not inspection_rows:
            return []

        link_rows = [
            row
            async for row in queries.get_indicator_inspection_image_links_by_equipment(conn, equipment_id=equipment_id)
        ]
        return self._build_aggregates(inspection_rows, link_rows)

    async def save(self, conn, inspection: IndicatorInspection, force: bool = False) -> IndicatorInspection:
        """
        Save indicator inspection with image link synchronization and optimistic concurrency control.
        Must be called within transaction. The caller checks that the reading matches the indicator type.

        Args:
            conn: Database connection
            inspection: Indicator inspection data to save
            force: If True, ignore server_modified_at

        Raises:
            ValueError: If indicator_id of an existing inspection is changed
            ConcurrentModificationError: If concurrent modification detected (force=False)
        """
        inspection_id = inspection.id
        current = await self.get_by_id(conn, inspection_id)

        if current:
            if inspection.indicator_id != current.indicator_id:
                raise ValueError(f"Cannot change indicator_id of indicator inspection {inspection_id}")

            if not (force or settings.disable_optimistic_locking):
                # Image links are not checked for "extra children", same as in IeskInspectionRepository.save
                OptimisticLockingValidator.validate_object(server_obj=current, client_obj=inspection)

        await queries.upsert_indicator_inspection(
            conn,
            id=inspection_id,
            indicator_id=inspection.indicator_id,
            inspector_id=inspection.inspector_id,
            inspected_at=inspection.inspected_at,
            is_triggered=inspection.is_triggered,
            dust_percent=inspection.dust_percent,
            comment=inspection.comment,
            is_deleted=inspection.is_deleted,
            server_modified_at=datetime.now(timezone.utc),
        )

        await self._sync_image_links(conn, inspection_id, inspection.image_links)

        result = await self.get_by_id(conn, inspection_id)
        if result is None:
            raise ValueError(f"Indicator inspection {inspection_id} not found after save")
        return result

    async def _sync_image_links(self, conn, inspection_id: UUID, image_links: Sequence[IndicatorInspectionImageLink]):
        """
        Synchronize image links: upsert all incoming, mark missing ones as deleted.
        Same rules as InspectionRepository._sync_image_links.
        """
        existing_ids = {
            row["image_id"]
            async for row in queries.get_indicator_inspection_image_links(conn, indicator_inspection_id=inspection_id)
        }
        incoming_ids = {link.image_id for link in image_links}

        for link in image_links:
            await queries.upsert_indicator_inspection_image_link(
                conn,
                indicator_inspection_id=inspection_id,
                image_id=link.image_id,
                is_deleted=link.is_deleted,
            )

        for image_id in existing_ids - incoming_ids:
            await queries.mark_indicator_inspection_image_link_deleted(
                conn, indicator_inspection_id=inspection_id, image_id=image_id
            )
