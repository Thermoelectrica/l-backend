"""Checklist state repository"""

import json
from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.models.checklist_state import ChecklistStateItem
from app.utils.async_wrapper import AsyncWrapper

# Load queries
_queries = aiosql.from_path("app/queries/checklist_state.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class ChecklistStateRepository:
    """Read-only repository: the state is derived from inspections and is not stored anywhere"""

    async def get_by_plant_id(self, conn, plant_id: UUID) -> list[ChecklistStateItem]:
        """Get the latest answer for every checklist parameter of every piece of equipment of a plant"""
        state = []
        async for row in queries.get_checklist_state_by_plant(conn, plant_id=plant_id):
            item_data = {k: v for k, v in row.items() if k != "value_json"}
            state.append(ChecklistStateItem(**item_data, value=json.loads(row["value_json"])))
        return state
