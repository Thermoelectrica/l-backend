"""Inspector repository"""

from datetime import datetime
from typing import List, Optional

import aiosql
from aiosql.queries import Queries

from app.config import settings
from app.constants import DEFAULT_MODIFIED_SINCE
from app.models.inspector import AccessLevel, Inspector
from app.utils.async_wrapper import AsyncWrapper

# Load queries
_queries = aiosql.from_path("app/queries/inspector.sql", settings.db_driver)
queries: Queries = AsyncWrapper(_queries) if settings.db_driver == "psycopg2" else _queries  # type: ignore[assignment]


class InspectorRepository:
    """Repository for Inspector aggregate. Modified only through the /admin API"""

    async def get_all(self, conn, modified_since: datetime = DEFAULT_MODIFIED_SINCE) -> List[Inspector]:
        """Get all inspectors (without password_hash), optionally filtered by modification date"""
        inspectors = [row async for row in queries.get_all_inspectors(conn, modified_since=modified_since)]
        return [Inspector(**row) for row in inspectors]

    async def get_by_id(self, conn, inspector_id: int) -> Optional[Inspector]:
        """Get inspector by ID"""
        row = await queries.get_by_id(conn, id=inspector_id)
        if row:
            return Inspector(**row)
        return None

    async def get_for_update(self, conn, inspector_id: int) -> Optional[Inspector]:
        """Get inspector and lock the row. Must be called within transaction."""
        row = await queries.get_inspector_for_update(conn, id=inspector_id)
        if row:
            return Inspector(**row)
        return None

    async def lock_active_admin_ids(self, conn) -> set[int]:
        """
        Lock all active administrators and return their IDs. Must be called within transaction,
        before get_for_update: the reverse order may deadlock with a concurrent request.
        """
        return {row["id"] async for row in queries.lock_active_admins(conn)}

    async def create(
        self,
        conn,
        full_name: str,
        username: str,
        password_hash: str,
        access_level: AccessLevel,
        is_internal: bool,
        is_admin: bool,
    ) -> Inspector:
        """Create inspector. The ID is assigned by the database."""
        row = await queries.create_inspector(
            conn,
            full_name=full_name,
            username=username,
            password_hash=password_hash,
            access_level=access_level.value,
            is_internal=is_internal,
            is_admin=is_admin,
        )
        return Inspector(**row)

    async def update(self, conn, inspector: Inspector) -> Inspector:
        """Update the editable fields of an existing inspector"""
        row = await queries.update_inspector(
            conn,
            id=inspector.id,
            full_name=inspector.full_name,
            access_level=inspector.access_level.value,
            is_internal=inspector.is_internal,
            is_admin=inspector.is_admin,
            is_deleted=inspector.is_deleted,
        )
        return Inspector(**row)

    async def reset_password(self, conn, inspector_id: int, password_hash: str) -> None:
        """Set a new password without checking the old one"""
        await queries.reset_inspector_password(conn, id=inspector_id, password_hash=password_hash)
