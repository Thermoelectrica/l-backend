"""DefectGroup repository: input data for defect group calculation and saved calculations"""

import json
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.constants import DEFAULT_MODIFIED_SINCE
from app.models.defect_group import DefectGroupCalculation, DefectGroupResponse
from app.utils.async_wrapper import AsyncWrapper

# Load queries
_queries = aiosql.from_path("app/queries/defect_group.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class DefectGroupRepository:
    """Repository for defect group input data and saved calculations (one per inspection step)"""

    async def get_input(self, conn, inspection_step_id: UUID) -> Optional[dict[str, Any]]:
        """Get inspection step with defect type, equipment type and plant_id, or None if not found"""
        row = await queries.get_defect_group_input(conn, inspection_step_id=inspection_step_id)
        return dict(row) if row else None

    async def get_defect_report_step_ids(
        self, conn, plant_id: UUID, from_date: datetime = DEFAULT_MODIFIED_SINCE
    ) -> list[UUID]:
        """Get IDs of not deleted DEFECT_REPORT steps of a plant, optionally only those started since from_date"""
        return [
            row["id"] async for row in queries.get_defect_report_step_ids(conn, plant_id=plant_id, from_date=from_date)
        ]

    async def get_calculations_by_plant_id(
        self, conn, plant_id: UUID, modified_since: datetime = DEFAULT_MODIFIED_SINCE
    ) -> list[DefectGroupCalculation]:
        """Get saved calculations of a plant, optionally filtered by modification date"""
        calculations = []
        async for row in queries.get_defect_group_calculations_by_plant_id(
            conn, plant_id=plant_id, modified_since=modified_since
        ):
            row_dict = dict(row)
            # asyncpg returns JSONB as a string, psycopg2 — already parsed
            if isinstance(row_dict["triggered_rules"], str):
                row_dict["triggered_rules"] = json.loads(row_dict["triggered_rules"])
            calculations.append(DefectGroupCalculation(**row_dict))
        return calculations

    async def save_calculation(self, conn, plant_id: UUID, result: DefectGroupResponse) -> None:
        """Insert or update the calculation of an inspection step; an unchanged result is not rewritten"""
        await queries.upsert_defect_group_calculation(
            conn,
            inspection_step_id=result.inspection_step_id,
            plant_id=plant_id,
            level=result.level,
            method=result.method.value,
            description=result.description,
            comment=result.comment,
            triggered_rules=json.dumps([rule.model_dump() for rule in result.triggered_rules], ensure_ascii=False),
            server_modified_at=datetime.now(timezone.utc),
        )
