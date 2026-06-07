from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


class ScheduledActionCreateRequest(BaseModel):
    action_id: UUID
    schedule_type: str = Field(..., pattern="^(cron|interval|one_time)$")
    schedule_value: str = Field(..., min_length=1, max_length=255)
    input_payload: Optional[dict] = Field(default={})
    is_active: bool = Field(default=True)
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ScheduledActionUpdateRequest(BaseModel):
    schedule_value: Optional[str] = Field(None, max_length=255)
    input_payload: Optional[dict] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None


class ScheduledActionResponse(BaseModel):
    id: UUID
    action_id: UUID
    schedule_type: str
    schedule_value: str
    input_payload: dict
    is_active: bool
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
