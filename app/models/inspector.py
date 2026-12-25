"""Inspector model"""

from datetime import datetime
from enum import Enum
from typing import List

from pydantic import BaseModel, ConfigDict, Field


class AccessLevel(str, Enum):
    """
    Access level for inspectors.

    - READ: Can only perform GET operations
    - INSPECT: Can perform GET operations and add inspections/defects
    - MODIFY: Can perform all operations including claiming plants and modifying equipment
    - VERIFY: Everything MODIFY can do, plus verification operations
    """

    READ = "READ"
    INSPECT = "INSPECT"
    MODIFY = "MODIFY"
    VERIFY = "VERIFY"


class Inspector(BaseModel):
    """Inspector aggregate (read-only reference data)"""

    id: int
    full_name: str
    username: str
    is_internal: bool = False
    # Internal only - excluded from API responses to prevent disclosure
    access_level: AccessLevel = Field(default=AccessLevel.READ, exclude=True)
    is_admin: bool = Field(default=False, exclude=True)
    is_deleted: bool = False
    server_modified_at: datetime


class CurrentInspector(BaseModel):
    """The current user as seen by themselves. Unlike Inspector, exposes the access rights"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    username: str
    access_level: AccessLevel
    is_admin: bool


class InspectorListResponse(BaseModel):
    """List of Inspector items"""

    items: List[Inspector]
