"""DefectGroup repository: reads inspection step data for defect group calculation"""

from typing import Any, Optional
from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.utils.async_wrapper import AsyncWrapper

# Load queries
_queries = aiosql.from_path("app/queries/defect_group.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class DefectGroupRepository:
    """Read-only repository for defect group input data"""

    async def get_input(self, conn, inspection_step_id: UUID) -> Optional[dict[str, Any]]:
        """Get inspection step with defect type, equipment type and plant_id, or None if not found"""
        row = await queries.get_defect_group_input(conn, inspection_step_id=inspection_step_id)
        return dict(row) if row else None
