"""Indicator aggregate models.

An indicator is a replaceable aqua, dust or oil indicator installed on equipment. What is installed now is not
stored, see the rule in db/migrations/V34__indicator.sql.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IndicatorType(str, Enum):
    """Indicator type. Mirrors the PostgreSQL enum lesiv.indicator_type."""

    AQUA = "AQUA"
    DUST = "DUST"
    OIL = "OIL"


class Indicator(BaseModel):
    """Indicator aggregate root"""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    # equipment_id and indicator_type never change: an indicator moved to other equipment is a new record
    equipment_id: UUID
    indicator_type: IndicatorType
    # Code of the indicator itself, not of the place (equipment.aqua_qr_code etc.)
    qr_code: str = Field(min_length=1)
    installed_at: datetime
    installed_by_inspector_id: int
    # Set when the indicator is removed without a replacement or moved, not when it is replaced
    removed_at: Optional[datetime] = None
    removed_by_inspector_id: Optional[int] = None
    is_deleted: bool = False
    server_modified_at: datetime

    @model_validator(mode="after")
    def check_removal_is_complete(self) -> "Indicator":
        if (self.removed_at is None) != (self.removed_by_inspector_id is None):
            raise ValueError("removed_at and removed_by_inspector_id must be set together")
        return self


class IndicatorListResponse(BaseModel):
    """Wrapped response for indicator list with items key"""

    # No lightweight list item model: the aggregate is only a few scalar attributes wide
    items: list[Indicator]
