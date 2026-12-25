"""ChecklistTemplate repository"""

import json
from datetime import datetime
from typing import Optional

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.constants import DEFAULT_MODIFIED_SINCE
from app.models.checklist_template import ChecklistTemplate, ChecklistTemplateItem
from app.utils.async_wrapper import AsyncWrapper

# Load queries
_queries = aiosql.from_path("app/queries/checklist_template.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class ChecklistTemplateRepository:
    """Repository for ChecklistTemplate aggregate (read-only: templates are managed by hand-written SQL)"""

    async def get_all(self, conn, modified_since: datetime = DEFAULT_MODIFIED_SINCE) -> list[ChecklistTemplate]:
        """Get all checklist templates with items, optionally filtered by modification date"""
        template_rows = [row async for row in queries.get_all_checklist_templates(conn, modified_since=modified_since)]
        if not template_rows:
            return []

        items_by_template: dict[int, list[ChecklistTemplateItem]] = {}
        async for row in queries.get_all_checklist_template_items(conn):
            items_by_template.setdefault(row["checklist_template_id"], []).append(self._build_item(row))

        return [ChecklistTemplate(**row, items=items_by_template.get(row["id"], [])) for row in template_rows]

    async def get_by_id(self, conn, template_id: int) -> Optional[ChecklistTemplate]:
        """Get checklist template by ID with items"""
        template_row = await queries.get_by_id(conn, id=template_id)
        if not template_row:
            return None

        items = [
            self._build_item(row)
            async for row in queries.get_checklist_template_items(conn, checklist_template_id=template_id)
        ]
        return ChecklistTemplate(**template_row, items=items)

    @staticmethod
    def _build_item(row) -> ChecklistTemplateItem:
        item_data = {k: v for k, v in row.items() if k != "checklist_template_id"}
        # asyncpg returns JSONB as a string, psycopg2 — already parsed
        if isinstance(item_data["config"], str):
            item_data["config"] = json.loads(item_data["config"])
        return ChecklistTemplateItem(**item_data)
