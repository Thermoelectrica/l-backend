"""Models of the /admin API (user management)"""

from datetime import datetime
from typing import Annotated, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

from app.models.auth import NewPassword
from app.models.inspector import AccessLevel

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class AdminInspector(BaseModel):
    """Inspector as seen by an administrator. Unlike Inspector, exposes the access rights"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str
    access_level: AccessLevel
    is_internal: bool
    is_admin: bool
    is_deleted: bool
    server_modified_at: datetime


class AdminInspectorListResponse(BaseModel):
    """List of inspectors for an administrator"""

    items: list[AdminInspector]


class CreateInspectorRequest(BaseModel):
    """Request for creating an inspector"""

    # A misspelled flag must be an error rather than a silently different set of rights
    model_config = ConfigDict(extra="forbid")

    full_name: NonEmptyStr
    username: NonEmptyStr
    password: NewPassword
    access_level: AccessLevel
    is_internal: bool = False
    is_admin: bool = False
    # Grant access to all plants existing at the moment. Internal inspectors only
    grant_all_plants: bool = False

    @model_validator(mode="after")
    def check_grant_all_plants(self) -> "CreateInspectorRequest":
        """External inspectors are limited to plants granted to them explicitly"""
        if self.grant_all_plants and not self.is_internal:
            raise ValueError("grant_all_plants is allowed only for internal inspectors")
        return self


class UpdateInspectorRequest(BaseModel):
    """Partial update of an inspector: fields that are not sent stay unchanged"""

    # Rejects attempts to change username or password here instead of ignoring them
    model_config = ConfigDict(extra="forbid")

    full_name: Optional[NonEmptyStr] = None
    access_level: Optional[AccessLevel] = None
    is_internal: Optional[bool] = None
    is_admin: Optional[bool] = None
    is_deleted: Optional[bool] = None

    @model_validator(mode="after")
    def check_no_explicit_nulls(self) -> "UpdateInspectorRequest":
        """None only means "not sent": none of the fields is nullable"""
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} must not be null")
        return self


class ResetPasswordRequest(BaseModel):
    """Request for setting a new password by an administrator"""

    new_password: NewPassword


class AdminPlantListItem(BaseModel):
    """Plant item for choosing what to grant access to"""

    id: UUID
    name: str
    is_deleted: bool


class AdminPlantListResponse(BaseModel):
    """List of plants for an administrator"""

    items: list[AdminPlantListItem]
