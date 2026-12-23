"""Plant access repository"""

from uuid import UUID

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.models.admin import AdminPlantListItem
from app.utils.async_wrapper import AsyncWrapper

# Load queries with configurable driver
_queries = aiosql.from_path("app/queries/permission.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class PlantAccessRepository:
    """
    Manages plant access of any inspector on behalf of an administrator.
    Permissions of the current user are the responsibility of PermissionService.
    """

    async def get_all_plants(self, conn) -> list[AdminPlantListItem]:
        """Get all plants regardless of who has access to them"""
        return [AdminPlantListItem(**row) async for row in queries.get_plants_for_admin(conn)]

    async def get_plants_of_inspector(self, conn, inspector_id: int) -> list[AdminPlantListItem]:
        """Get plants the inspector has access to"""
        return [
            AdminPlantListItem(**row) async for row in queries.get_plants_of_inspector(conn, inspector_id=inspector_id)
        ]

    async def plant_exists(self, conn, plant_id: UUID) -> bool:
        """Check that the plant exists (including logically deleted ones)"""
        row = await queries.plant_exists(conn, plant_id=plant_id)
        return bool(row and row["plant_exists"])

    async def has_access(self, conn, inspector_id: int, plant_id: UUID) -> bool:
        """Check if the inspector has access to the plant"""
        row = await queries.check_plant_access(conn, inspector_id=inspector_id, plant_id=plant_id)
        return bool(row and row["has_access"])

    async def grant(self, conn, inspector_id: int, plant_id: UUID) -> None:
        """Grant access to one plant"""
        await queries.grant_plant_access(conn, inspector_id=inspector_id, plant_id=plant_id)

    async def grant_all(self, conn, inspector_id: int) -> None:
        """Grant access to every plant that is not deleted"""
        await queries.grant_all_plants_access(conn, inspector_id=inspector_id)

    async def revoke(self, conn, inspector_id: int, plant_id: UUID) -> None:
        """Revoke access to one plant"""
        await queries.revoke_plant_access(conn, inspector_id=inspector_id, plant_id=plant_id)
