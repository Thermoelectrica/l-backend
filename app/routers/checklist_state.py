"""Checklist state router - latest checklist answers combined from all inspections"""

from uuid import UUID

from fastapi import APIRouter, Depends

from app.database import get_db_connection
from app.dependencies.permissions import get_permission_service
from app.models.checklist_state import ChecklistStateItem
from app.repositories.checklist_state import ChecklistStateRepository
from app.services.permission_service import PermissionService

router = APIRouter(prefix="/checklist-state", tags=["checklist-state"])
checklist_state_repo = ChecklistStateRepository()


@router.get("/by_plant_id/{plant_id}", response_model=list[ChecklistStateItem])
async def get_checklist_state_by_plant_id(
    plant_id: UUID,
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """
    Get the latest non-null answer for every checklist parameter of every piece of equipment of the plant.

    There is no modified_since: the state is derived, and deleting an inspection can bring back an older answer.
    """
    await permission_service.require_plant_access(plant_id)

    return await checklist_state_repo.get_by_plant_id(conn, plant_id)
