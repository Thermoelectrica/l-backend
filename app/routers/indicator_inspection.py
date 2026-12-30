"""Indicator inspection router - checks of aqua, dust and oil indicators"""

import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.constants import DEFAULT_MODIFIED_SINCE
from app.database import get_db_connection
from app.dependencies.permissions import get_permission_service
from app.exceptions import ConcurrentModificationError
from app.models.indicator import IndicatorType
from app.models.indicator_inspection import IndicatorInspection, IndicatorInspectionListResponse
from app.models.inspector import AccessLevel
from app.repositories.indicator import IndicatorRepository
from app.repositories.indicator_inspection import IndicatorInspectionRepository
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/indicator-inspection", tags=["indicator-inspection"])
indicator_inspection_repo = IndicatorInspectionRepository()
indicator_repo = IndicatorRepository()

READING_FIELDS = {
    IndicatorType.AQUA: "is_triggered",
    IndicatorType.DUST: "dust_percent",
    IndicatorType.OIL: "is_triggered",
}


@router.get("/all", response_model=IndicatorInspectionListResponse)
async def get_all_indicator_inspections(
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return indicator inspections modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get all indicator inspections (lightweight list) from accessible plants,
    optionally filtered by modification date"""
    rows = await indicator_inspection_repo.get_all(conn, modified_since=modified_since)

    accessible_plant_ids = set(await permission_service.filter_accessible_plants(list({pid for pid, _ in rows})))
    return IndicatorInspectionListResponse(items=[item for pid, item in rows if pid in accessible_plant_ids])


@router.get("/by_id/{inspection_id}", response_model=IndicatorInspection)
async def get_indicator_inspection_by_id(
    inspection_id: UUID,
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get specific indicator inspection with image links"""
    plant_id = await permission_service.get_plant_id_from_indicator_inspection(inspection_id)
    if not plant_id:
        raise HTTPException(status_code=404, detail="Indicator inspection not found")
    await permission_service.require_plant_access(plant_id)

    inspection = await indicator_inspection_repo.get_by_id(conn, inspection_id)
    if not inspection:
        raise HTTPException(status_code=404, detail="Indicator inspection not found")
    return inspection


@router.get("/by_plant_id/{plant_id}", response_model=list[IndicatorInspection])
async def get_indicator_inspections_by_plant_id(
    plant_id: UUID,
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return indicator inspections modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get all indicator inspections for plant (full aggregates with image links),
    optionally filtered by modification date"""
    await permission_service.require_plant_access(plant_id)

    return await indicator_inspection_repo.get_by_plant_id(conn, plant_id, modified_since=modified_since)


@router.get("/by_equipment_id/{equipment_id}", response_model=list[IndicatorInspection])
async def get_indicator_inspections_by_equipment_id(
    equipment_id: UUID,
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get inspections of all indicators ever installed on equipment, newest first by inspected_at"""
    plant_id = await permission_service.get_plant_id_from_equipment(equipment_id)
    if not plant_id:
        raise HTTPException(status_code=404, detail="Equipment not found")
    await permission_service.require_plant_access(plant_id)

    return await indicator_inspection_repo.get_by_equipment_id(conn, equipment_id)


@router.put("", response_model=IndicatorInspection)
async def upsert_indicator_inspection(
    inspection: IndicatorInspection,
    force: bool = Query(
        default=False,
        description="If true, ignore server_modified_at",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """
    Create or replace indicator inspection with image links.

    Rules:
    - The reading must match the indicator type (400): is_triggered for AQUA and OIL, dust_percent (0-100) for DUST
    - The indicator may already be replaced, removed or deleted: the inspection may arrive late from an offline device
    - indicator_id of an existing inspection cannot be changed (400)
    - force=false (default):
      - Validates server_modified_at for existing inspection (409 on mismatch)
      - Ignores server_modified_at for new inspection
    - force=true:
      - Ignores server_modified_at validation
    - Image links missing from the request are marked as deleted (same as inspection image links)
    - Permission: INSPECT access level and access to the plant of the equipment. No plant claim is required.
    """
    try:
        async with conn.transaction():
            permission_service.require_access_level(AccessLevel.INSPECT)

            plant_id = await permission_service.get_plant_id_from_indicator(inspection.indicator_id)
            if not plant_id:
                raise ValueError(f"Indicator {inspection.indicator_id} not found")
            await permission_service.require_plant_access(plant_id)

            indicator = await indicator_repo.get_by_id(conn, inspection.indicator_id)
            if not indicator:
                raise ValueError(f"Indicator {inspection.indicator_id} not found")
            reading_field = READING_FIELDS[indicator.indicator_type]
            if getattr(inspection, reading_field) is None:
                raise ValueError(f"{reading_field} is required for {indicator.indicator_type.value} indicators")

            result = await indicator_inspection_repo.save(conn, inspection, force=force)
        return result
    except ConcurrentModificationError as e:
        logger.warning(
            "Concurrent modification detected for indicator inspection",
            extra={
                "indicator_inspection_id": str(inspection.id),
                "conflict": e.conflict_error.model_dump(mode="json"),
            },
        )
        raise HTTPException(status_code=409, detail=e.conflict_error.model_dump(mode="json"))
    except ValueError as e:
        logger.warning(
            "Invalid indicator inspection data",
            extra={"indicator_inspection_id": str(inspection.id), "error": str(e)},
        )
        raise HTTPException(status_code=400, detail=str(e))
