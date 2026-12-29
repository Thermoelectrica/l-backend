"""Admin plant router - plants an administrator can grant access to"""

from fastapi import APIRouter, Depends

from app.database import get_db_connection
from app.dependencies.auth import require_admin
from app.models.admin import AdminPlantListResponse
from app.repositories.plant_access import PlantAccessRepository

router = APIRouter(prefix="/admin/plant", tags=["admin"], dependencies=[Depends(require_admin)])
plant_access_repo = PlantAccessRepository()


@router.get("/all", response_model=AdminPlantListResponse)
async def get_all_plants_for_admin(conn=Depends(get_db_connection)):
    """
    Get all plants, including those the administrator has no access to.

    Only IDs and names: this does not give access to the plants themselves.
    """
    return AdminPlantListResponse(items=await plant_access_repo.get_all_plants(conn))
