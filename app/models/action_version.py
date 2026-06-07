import uuid
from datetime import datetime, timezone

from sqlalchemy import Index, JSON, UniqueConstraint
from sqlmodel import Field, SQLModel


class ActionVersion(SQLModel, table=True):
    __tablename__ = "action_versions"
    __table_args__ = (
        UniqueConstraint("action_id", "version_number", name="uq_action_version_number"),
        Index("ix_action_versions_action_id", "action_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    action_id: uuid.UUID = Field(foreign_key="actions.id")
    version_number: int = Field(ge=1)
    definition_json: dict = Field(default={}, sa_type=JSON)
    is_active: bool = Field(default=False)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
