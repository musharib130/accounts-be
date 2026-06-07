from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GrantPermissionRequest(BaseModel):
    user_id: UUID
    action_id: UUID


class PermissionResponse(BaseModel):
    id: UUID
    user_id: UUID
    action_id: UUID
    is_active: bool
    granted_by: UUID
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
