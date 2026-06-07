import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import Index, JSON
from sqlmodel import Field, SQLModel


class ScheduleType(str, Enum):
    CRON = "cron"
    INTERVAL = "interval"
    ONE_TIME = "one_time"


class ScheduledAction(SQLModel, table=True):
    __tablename__ = "scheduled_actions"
    __table_args__ = (
        Index("ix_scheduled_actions_action_id", "action_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    action_id: uuid.UUID = Field(foreign_key="actions.id")
    schedule_type: ScheduleType
    schedule_value: str = Field(max_length=255)
    input_payload: dict = Field(default={}, sa_type=JSON)
    is_active: bool = Field(default=True)
    start_date: datetime | None = Field(default=None)
    end_date: datetime | None = Field(default=None)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column_kwargs={"onupdate": lambda: datetime.now(timezone.utc)},
    )
