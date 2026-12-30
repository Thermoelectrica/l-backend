"""Indicator router - replaceable aqua, dust and oil indicators installed on equipment"""

import logging
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.constants import DEFAULT_MODIFIED_SINCE
from app.database import get_db_connection
from app.dependencies.permissions import get_permission_service
from app.exceptions import ConcurrentModificationError
from app.models.indicator import Indicator, IndicatorListResponse
from app.models.inspector import AccessLevel
from app.repositories.indicator import IndicatorRepository
from app.services.permission_service import PermissionService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/indicator", tags=["indicator"])
indicator_repo = IndicatorRepository()


@router.get("/all", response_model=IndicatorListResponse)
async def get_all_indicators(
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return indicators modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get all indicators from accessible plants, optionally filtered by modification date"""
    rows = await indicator_repo.get_all(conn, modified_since=modified_since)

    accessible_plant_ids = set(await permission_service.filter_accessible_plants(list({pid for pid, _ in rows})))
    return IndicatorListResponse(items=[item for pid, item in rows if pid in accessible_plant_ids])


@router.get("/by_id/{indicator_id}", response_model=Indicator)
async def get_indicator_by_id(
    indicator_id: UUID,
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get specific indicator"""
    plant_id = await permission_service.get_plant_id_from_indicator(indicator_id)
    if not plant_id:
        raise HTTPException(status_code=404, detail="Indicator not found")
    await permission_service.require_plant_access(plant_id)

    indicator = await indicator_repo.get_by_id(conn, indicator_id)
    if not indicator:
        raise HTTPException(status_code=404, detail="Indicator not found")
    return indicator


@router.get("/by_plant_id/{plant_id}", response_model=list[Indicator])
async def get_indicators_by_plant_id(
    plant_id: UUID,
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return indicators modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get all indicators for plant, including removed, replaced and deleted ones,
    optionally filtered by modification date"""
    await permission_service.require_plant_access(plant_id)

    return await indicator_repo.get_by_plant_id(conn, plant_id, modified_since=modified_since)


@router.get("/by_equipment_id/{equipment_id}", response_model=list[Indicator])
async def get_indicators_by_equipment_id(
    equipment_id: UUID,
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """Get the indicator history of equipment, newest first by installed_at"""
    plant_id = await permission_service.get_plant_id_from_equipment(equipment_id)
    if not plant_id:
        raise HTTPException(status_code=404, detail="Equipment not found")
    await permission_service.require_plant_access(plant_id)

    return await indicator_repo.get_by_equipment_id(conn, equipment_id)


@router.put("", response_model=Indicator)
async def upsert_indicator(
    indicator: Indicator,
    force: bool = Query(
        default=False,
        description="If true, ignore server_modified_at",
    ),
    conn=Depends(get_db_connection),
    permission_service: PermissionService = Depends(get_permission_service),
):
    """
    Create or change an indicator.

    Rules:
    - Replacing an indicator is a single PUT of the new one, the old one is not changed. The current indicator
      is the non-deleted one with the latest installed_at for the equipment and type, unless it has removed_at
    - removed_at and removed_by_inspector_id are set when an indicator is removed without a replacement or moved
    - equipment_id and indicator_type of an existing indicator cannot be changed (400)
    - force=false (default):
      - Validates server_modified_at for existing indicator (409 on mismatch)
      - Ignores server_modified_at for new indicator
    - force=true:
      - Ignores server_modified_at validation
    - Permission: INSPECT access level and access to the plant of the equipment. No plant claim is required.
    """
    try:
        async with conn.transaction():
            permission_service.require_access_level(AccessLevel.INSPECT)

            plant_id = await permission_service.get_plant_id_from_equipment(indicator.equipment_id)
            if not plant_id:
                raise ValueError(f"Equipment {indicator.equipment_id} not found")
            await permission_service.require_plant_access(plant_id)

            result = await indicator_repo.save(conn, indicator, force=force)
        return result
    except ConcurrentModificationError as e:
        logger.warning(
            "Concurrent modification detected for indicator",
            extra={
                "indicator_id": str(indicator.id),
                "conflict": e.conflict_error.model_dump(mode="json"),
            },
        )
        raise HTTPException(status_code=409, detail=e.conflict_error.model_dump(mode="json"))
    except ValueError as e:
        logger.warning(
            "Invalid indicator data",
            extra={"indicator_id": str(indicator.id), "error": str(e)},
        )
        raise HTTPException(status_code=400, detail=str(e))
