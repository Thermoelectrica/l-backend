"""Admin inspector router - user management"""

import logging
from datetime import datetime, timezone
from typing import Annotated, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, status

from app.database import get_db_connection
from app.dependencies.auth import require_admin
from app.models.admin import (
    AdminInspector,
    AdminInspectorListResponse,
    AdminPlantListResponse,
    CreateInspectorRequest,
    ResetPasswordRequest,
    UpdateInspectorRequest,
)
from app.models.inspector import Inspector
from app.models.log import LogEntityType, LogEntry, LogOperation
from app.repositories.auth import AuthRepository
from app.repositories.inspector import InspectorRepository
from app.repositories.log import LogRepository
from app.repositories.plant_access import PlantAccessRepository
from app.services.auth import AuthService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/inspector", tags=["admin"], dependencies=[Depends(require_admin)])
inspector_repo = InspectorRepository()
plant_access_repo = PlantAccessRepository()
auth_repo = AuthRepository()
log_repo = LogRepository()

# inspector.id is a 32-bit integer: a larger value must be a 422, not a database driver error
InspectorId = Annotated[int, Path(ge=1, le=2**31 - 1)]


async def _write_audit_log(
    conn,
    admin: Inspector,
    inspector_id: int,
    op: LogOperation,
    message: str,
    data: Optional[dict] = None,
    plant_id: Optional[UUID] = None,
) -> None:
    """Record who changed whom. Must be called in the same transaction as the change itself."""
    entry = LogEntry(
        logged_at=datetime.now(timezone.utc),
        plant_id=plant_id,
        inspector_id=admin.id,
        entity_id=str(inspector_id),
        entity_type=LogEntityType.INSPECTOR,
        op=op,
        data=data,
        message=message,
    )
    await log_repo.insert_batch(conn, [entry])
    logger.info(f"{message}: administrator {admin.id} -> inspector {inspector_id}")


def _require_found(inspector: Optional[Inspector]) -> Inspector:
    if inspector is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inspector not found")
    return inspector


@router.get("/all", response_model=AdminInspectorListResponse)
async def get_all_inspectors_for_admin(conn=Depends(get_db_connection)):
    """Get all inspectors with their access rights, including deleted ones"""
    inspectors = await inspector_repo.get_all(conn)
    return AdminInspectorListResponse(items=[AdminInspector.model_validate(i) for i in inspectors])


@router.get("/by_id/{inspector_id}", response_model=AdminInspector)
async def get_inspector_for_admin(inspector_id: InspectorId, conn=Depends(get_db_connection)):
    """Get inspector with access rights"""
    return AdminInspector.model_validate(_require_found(await inspector_repo.get_by_id(conn, inspector_id)))


@router.post("", response_model=AdminInspector, status_code=status.HTTP_201_CREATED)
async def create_inspector(
    request: CreateInspectorRequest,
    admin: Inspector = Depends(require_admin),
    conn=Depends(get_db_connection),
):
    """
    Create an inspector.

    A new inspector has no access to existing plants unless grant_all_plants is set.
    Returns 400 if the username is already taken.
    """
    password_hash = AuthService.hash_password(request.password)

    async with conn.transaction():
        inspector = await inspector_repo.create(
            conn,
            full_name=request.full_name,
            username=request.username,
            password_hash=password_hash,
            access_level=request.access_level,
            is_internal=request.is_internal,
            is_admin=request.is_admin,
        )
        if request.grant_all_plants:
            await plant_access_repo.grant_all(conn, inspector.id)

        await _write_audit_log(
            conn,
            admin,
            inspector.id,
            LogOperation.CREATE,
            "Inspector created",
            data=request.model_dump(mode="json", exclude={"password"}),
        )

    return AdminInspector.model_validate(inspector)


@router.patch("/by_id/{inspector_id}", response_model=AdminInspector)
async def update_inspector(
    inspector_id: InspectorId,
    request: UpdateInspectorRequest,
    admin: Inspector = Depends(require_admin),
    conn=Depends(get_db_connection),
):
    """
    Change name, access level and flags. Fields that are not sent stay unchanged.

    - is_deleted=true deactivates the inspector: all their tokens stop working immediately
    - Returns 409 on an attempt to demote or deactivate the last active administrator
    """
    updates = request.model_dump(exclude_unset=True)

    async with conn.transaction():
        # Must come before get_for_update, see lock_active_admin_ids
        may_remove_admin = request.is_admin is False or request.is_deleted is True
        admin_ids = await inspector_repo.lock_active_admin_ids(conn) if may_remove_admin else set()

        current = _require_found(await inspector_repo.get_for_update(conn, inspector_id))

        if admin_ids == {inspector_id}:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote or deactivate the last active administrator",
            )

        changes = {field: value for field, value in updates.items() if getattr(current, field) != value}
        if not changes:
            return AdminInspector.model_validate(current)

        updated = await inspector_repo.update(conn, current.model_copy(update=changes))

        if changes.get("is_deleted"):
            # Otherwise old sessions would come back to life if the inspector is restored
            await auth_repo.revoke_all_tokens_for_inspector(conn, inspector_id)

        await _write_audit_log(
            conn,
            admin,
            inspector_id,
            LogOperation.DELETE if changes.get("is_deleted") else LogOperation.UPDATE,
            "Inspector updated",
            data={field: {"old": getattr(current, field), "new": value} for field, value in changes.items()},
        )

    return AdminInspector.model_validate(updated)


@router.post("/by_id/{inspector_id}/reset-password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    inspector_id: InspectorId,
    request: ResetPasswordRequest,
    admin: Inspector = Depends(require_admin),
    conn=Depends(get_db_connection),
) -> None:
    """
    Set a new password and revoke all refresh tokens of the inspector.

    Access tokens that were already issued are not revoked. To cut off access immediately,
    deactivate the inspector.
    """
    password_hash = AuthService.hash_password(request.new_password)

    async with conn.transaction():
        _require_found(await inspector_repo.get_for_update(conn, inspector_id))
        await inspector_repo.reset_password(conn, inspector_id, password_hash)
        await auth_repo.revoke_all_tokens_for_inspector(conn, inspector_id)
        await _write_audit_log(conn, admin, inspector_id, LogOperation.UPDATE, "Inspector password reset")


@router.get("/by_id/{inspector_id}/plants", response_model=AdminPlantListResponse)
async def get_inspector_plants(inspector_id: InspectorId, conn=Depends(get_db_connection)):
    """Get plants the inspector has access to"""
    _require_found(await inspector_repo.get_by_id(conn, inspector_id))
    return AdminPlantListResponse(items=await plant_access_repo.get_plants_of_inspector(conn, inspector_id))


async def _set_plant_access(conn, admin: Inspector, inspector_id: int, plant_id: UUID, allowed: bool) -> None:
    """Grant or revoke access. Does nothing if the inspector already is in the requested state."""
    async with conn.transaction():
        _require_found(await inspector_repo.get_for_update(conn, inspector_id))
        if not await plant_access_repo.plant_exists(conn, plant_id):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plant not found")
        if await plant_access_repo.has_access(conn, inspector_id, plant_id) == allowed:
            return

        if allowed:
            await plant_access_repo.grant(conn, inspector_id, plant_id)
        else:
            await plant_access_repo.revoke(conn, inspector_id, plant_id)

        await _write_audit_log(
            conn,
            admin,
            inspector_id,
            LogOperation.UPDATE,
            "Plant access granted" if allowed else "Plant access revoked",
            plant_id=plant_id,
        )


@router.put("/by_id/{inspector_id}/plants/{plant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def grant_inspector_plant_access(
    inspector_id: InspectorId,
    plant_id: UUID,
    admin: Inspector = Depends(require_admin),
    conn=Depends(get_db_connection),
) -> None:
    """Grant the inspector access to a plant. Safe to repeat."""
    await _set_plant_access(conn, admin, inspector_id, plant_id, allowed=True)


@router.delete("/by_id/{inspector_id}/plants/{plant_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_inspector_plant_access(
    inspector_id: InspectorId,
    plant_id: UUID,
    admin: Inspector = Depends(require_admin),
    conn=Depends(get_db_connection),
) -> None:
    """
    Revoke the inspector's access to a plant. Safe to repeat.

    The server stops serving the plant, but data already synchronized to the device stays there.
    """
    await _set_plant_access(conn, admin, inspector_id, plant_id, allowed=False)
