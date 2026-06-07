import uuid
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.journal_entry import JournalEntry

from tests.factories.journal_entry_factory import JournalEntryFactory


class TestJournalEntryModel:
    def test_journal_entry_creation(self):
        uid = uuid.uuid4()
        je = JournalEntryFactory.build(id=uid, description="Test")
        assert je.id == uid
        assert je.description == "Test"
        assert isinstance(je.id, uuid.UUID)

    def test_entry_date_defaults_to_now(self):
        je = JournalEntryFactory.build()
        assert je.entry_date is not None
        assert isinstance(je.entry_date, datetime)

    def test_description_required(self, db_session):
        with pytest.raises(IntegrityError):
            je = JournalEntryFactory.build(description=None)
            db_session.add(je)
            db_session.commit()

    def test_reference_optional(self):
        je = JournalEntryFactory.build(reference=None)
        assert je.reference is None
        je2 = JournalEntryFactory.build(reference="INV-001")
        assert je2.reference == "INV-001"

    def test_created_by_required(self, db_session):
        with pytest.raises(IntegrityError):
            je = JournalEntryFactory.build(created_by=None)
            db_session.add(je)
            db_session.commit()
