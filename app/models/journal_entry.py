import uuid
from datetime import datetime, timezone

from sqlmodel import Field, SQLModel


class JournalEntry(SQLModel, table=True):
    __tablename__ = "journal_entries"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    description: str = Field(max_length=500)
    reference: str | None = Field(default=None, max_length=100)
    entry_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: uuid.UUID = Field(foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
