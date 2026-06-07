import uuid
from datetime import datetime, timezone

from app.models.journal_entry import JournalEntry

from tests.factories.base import SQLModelFactory


class JournalEntryFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> JournalEntry:
        defaults = dict(
            id=uuid.uuid4(),
            description="Test journal entry",
            reference=None,
            entry_date=datetime.now(timezone.utc),
            created_by=uuid.uuid4(),
            created_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return JournalEntry(**defaults)
