import uuid
from datetime import datetime, timezone
from uuid import UUID

from sqlmodel import Field, SQLModel


class FiscalPeriod(SQLModel, table=True):
    __tablename__ = "fiscal_periods"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=255)
    start_date: datetime
    end_date: datetime
    is_closed: bool = Field(default=False)
    closed_at: datetime | None = Field(default=None)
    closed_by: uuid.UUID | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: uuid.UUID = Field(foreign_key="users.id")
