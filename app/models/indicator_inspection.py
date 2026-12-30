"""Indicator inspection aggregate models. One record is one check of an indicator (app.models.indicator)."""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class IndicatorInspectionImageLink(BaseModel):
    """Image link within indicator inspection (child entity)"""

    image_id: UUID
    is_deleted: bool = False


class IndicatorInspection(BaseModel):
    """Indicator inspection aggregate root"""

    model_config = ConfigDict(extra="ignore")

    id: UUID
    indicator_id: UUID  # Never changes
    inspector_id: int
    inspected_at: datetime
    # The reading: exactly one of the two, matching the indicator type
    is_triggered: Optional[bool] = None  # AQUA, OIL
    dust_percent: Optional[int] = Field(default=None, ge=0, le=100)  # DUST
    comment: Optional[str] = None
    is_deleted: bool = False
    server_modified_at: datetime
    image_links: list[IndicatorInspectionImageLink] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_single_reading(self) -> "IndicatorInspection":
        if (self.is_triggered is None) == (self.dust_percent is None):
            raise ValueError("Exactly one of is_triggered and dust_percent must be set")
        return self


class IndicatorInspectionListItem(BaseModel):
    """Lightweight indicator inspection item for list view"""

    id: UUID
    indicator_id: UUID
    inspector_id: int
    inspected_at: datetime
    is_triggered: Optional[bool] = None
    dust_percent: Optional[int] = None
    is_deleted: bool
    server_modified_at: datetime


class IndicatorInspectionListResponse(BaseModel):
    """Wrapped response for indicator inspection list with items key"""

    items: list[IndicatorInspectionListItem]
