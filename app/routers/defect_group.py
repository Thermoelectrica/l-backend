"""DefectGroup router: defect group (category) of an inspection step and saved calculations"""

import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.constants import DEFAULT_MODIFIED_SINCE
from app.database import get_db_connection
from app.dependencies.permissions import get_permission_service
from app.models.defect_group import DefectGroupCalculation, DefectGroupResponse
from app.repositories.defect_group import DefectGroupRepository
from app.services.defect_group import determine_defect_group
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/defect_group", tags=["defect-group"])
calculation_router = APIRouter(prefix="/defect_group_calculation", tags=["defect-group"])
defect_group_repo = DefectGroupRepository()


@router.get("", response_model=DefectGroupResponse)
async def get_defect_group(
    inspection_step_id: UUID = Query(..., description="Inspection step to determine the defect group for"),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get defect group (level 1-3) of an inspection step by the methodology rules.

    The 3-month temperature growth rule is not checked by this endpoint.
    The result is saved to lesiv.defect_group_calculation (one row per inspection step).
    """
    row = await defect_group_repo.get_input(conn, inspection_step_id)
    if not row:
        raise HTTPException(status_code=404, detail="Inspection step not found")
    await permission_service.require_plant_access(row["plant_id"])

    result = determine_defect_group(row)
    async with conn.transaction():
        await defect_group_repo.save_calculation(conn, row["plant_id"], result)
    return result


@calculation_router.get("/by_plant_id/{plant_id}", response_model=list[DefectGroupCalculation])
async def get_defect_group_calculations(
    plant_id: UUID,
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return calculations modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get saved defect group calculations for plant, optionally filtered by modification date.

    Nothing is recalculated here: steps that were never calculated are absent from the list.
    """
    await permission_service.require_plant_access(plant_id)

    return await defect_group_repo.get_calculations_by_plant_id(conn, plant_id, modified_since=modified_since)
