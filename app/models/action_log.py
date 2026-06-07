import uuid
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import Index, JSON
from sqlmodel import Field, SQLModel


class LogStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILURE = "failure"


class ActionLog(SQLModel, table=True):
    __tablename__ = "action_logs"
    __table_args__ = (
        Index("ix_action_logs_action_id", "action_id"),
        Index("ix_action_logs_triggered_by", "triggered_by"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    action_id: uuid.UUID = Field(foreign_key="actions.id")
    action_version_id: uuid.UUID = Field(foreign_key="action_versions.id")
    journal_entry_id: uuid.UUID | None = Field(default=None, foreign_key="journal_entries.id")
    triggered_by: uuid.UUID = Field(foreign_key="users.id")
    idempotency_key: str | None = Field(default=None, unique=True, max_length=255)
    status: LogStatus = Field(default=LogStatus.PENDING)
    error_message: str | None = Field(default=None)
    metadata_: dict | None = Field(default=None, sa_type=JSON, alias="metadata")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
