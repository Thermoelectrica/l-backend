"""Checklist state models"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.models.inspection import ChecklistAnswer


class ChecklistStateItem(BaseModel):
    """Latest answer for one checklist parameter of one piece of equipment (derived from inspections)"""

    equipment_id: UUID
    code: str
    value: ChecklistAnswer
    assessed_at: datetime
    template_id: int
    inspection_id: UUID
    inspection_step_id: UUID
