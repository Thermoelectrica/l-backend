"""DefectGroup router: defect group (category) of an inspection step"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.database import get_db_connection
from app.dependencies.permissions import get_permission_service
from app.models.defect_group import DefectGroupResponse
from app.repositories.defect_group import DefectGroupRepository
from app.services.defect_group import determine_defect_group
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/defect_group", tags=["defect-group"])
defect_group_repo = DefectGroupRepository()


@router.get("", response_model=DefectGroupResponse)
async def get_defect_group(
    inspection_step_id: UUID = Query(..., description="Inspection step to determine the defect group for"),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get defect group (level 1-3) of an inspection step by the methodology rules.

    The 3-month temperature growth rule is not checked by this endpoint.
    """
    row = await defect_group_repo.get_input(conn, inspection_step_id)
    if not row:
        raise HTTPException(status_code=404, detail="Inspection step not found")
    await permission_service.require_plant_access(row["plant_id"])

    return determine_defect_group(row)
