"""ChecklistTemplate aggregate models"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ChecklistValueType(str, Enum):
    """
    Type of a checklist answer. Mirrors the PostgreSQL enum lesiv.checklist_value_type: a new value needs
    a migration (ALTER TYPE ... ADD VALUE, in its own file), a member here and a branch in
    app.services.checklist_validator.
    """

    CONDITION = "CONDITION"  # 1 = normal, 2 = warning, 3 = danger, the same scale as IESK marks
    INTEGER = "INTEGER"
    DECIMAL = "DECIMAL"
    BOOLEAN = "BOOLEAN"
    TEXT = "TEXT"


class ChecklistTemplateItem(BaseModel):
    """Checklist item: a parameter (lesiv.checklist_parameter) placed in a template"""

    code: str
    name: str
    value_type: ChecklistValueType
    # INTEGER, DECIMAL: optional min, max, unit; not used by other types
    config: dict[str, Any] = Field(default_factory=dict)
    sort_order: int
    is_required: bool = False
    is_deleted: bool = False


class ChecklistTemplate(BaseModel):
    """ChecklistTemplate aggregate with items"""

    id: int
    name: str
    equipment_type_id: Optional[int] = None  # None = any equipment type
    is_deleted: bool = False
    server_modified_at: datetime
    items: list[ChecklistTemplateItem] = Field(default_factory=list)


class ChecklistTemplateListResponse(BaseModel):
    """List of ChecklistTemplate items"""

    items: list[ChecklistTemplate]
