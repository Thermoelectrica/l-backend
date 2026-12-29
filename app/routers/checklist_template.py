"""ChecklistTemplate router"""

from datetime import datetime

from fastapi import APIRouter, Depends, Query

from app.constants import DEFAULT_MODIFIED_SINCE
from app.database import get_db_connection
from app.models.checklist_template import ChecklistTemplateListResponse
from app.repositories.checklist_template import ChecklistTemplateRepository

router = APIRouter(prefix="/checklist-template", tags=["checklist-template"])
checklist_template_repo = ChecklistTemplateRepository()


@router.get("/all", response_model=ChecklistTemplateListResponse)
async def get_all_checklist_templates(
    modified_since: datetime = Query(
        DEFAULT_MODIFIED_SINCE,
        description="Only return checklist templates modified after this timestamp",
    ),
    conn=Depends(get_db_connection),
):
    """
    Get all checklist templates with items, optionally filtered by modification date.
    Retired templates and items are returned with is_deleted=true. Templates available for a plant
    are listed in plant.checklist_template_ids.
    """
    templates = await checklist_template_repo.get_all(conn, modified_since=modified_since)
    return ChecklistTemplateListResponse(items=templates)
