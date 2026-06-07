import uuid
from datetime import datetime, timezone

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class UserActionPermission(SQLModel, table=True):
    __tablename__ = "user_action_permissions"
    __table_args__ = (
        UniqueConstraint("user_id", "action_id", name="uq_user_action_permission"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="users.id")
    action_id: uuid.UUID = Field(foreign_key="actions.id")
    is_active: bool = Field(default=True)
    granted_by: uuid.UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column_kwargs={"onupdate": lambda: datetime.now(timezone.utc)},
    )
