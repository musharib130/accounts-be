from decimal import Decimal

import pytest

from app.core.exceptions import BadRequestException, NotFoundException, ValidationException
from app.models.account import AccountType
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine
from app.schemas.execution import JournalEntryCreateRequest, ManualEntryItem
from app.services.journal_entry_service import (
    create_manual_journal_entry,
    get_journal_entries,
    get_journal_entry,
    get_journal_entry_lines,
    reverse_journal_entry,
)
from app.services.execution_engine import execute_action
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.services.action_service import create_action
from tests.factories.account_factory import AccountFactory


class TestCreateManualJournalEntry:
    def test_success(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        req = JournalEntryCreateRequest(
            description="Manual entry",
            lines=[
                ManualEntryItem(type=LineType.DR, account_name="Cash", amount=Decimal("200")),
                ManualEntryItem(type=LineType.CR, account_name="Revenue", amount=Decimal("200")),
            ],
        )
        je = create_manual_journal_entry(db_session, req, user_id)

        assert je.description == "Manual entry"
        assert je.created_by == user_id

        lines = get_journal_entry_lines(db_session, je.id)
        assert len(lines) == 2

    def test_imbalanced(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        req = JournalEntryCreateRequest(
            description="Bad entry",
            lines=[
                ManualEntryItem(type=LineType.DR, account_name="Cash", amount=Decimal("100")),
                ManualEntryItem(type=LineType.CR, account_name="Revenue", amount=Decimal("50")),
            ],
        )
        with pytest.raises(BadRequestException):
            create_manual_journal_entry(db_session, req, user_id)

    def test_nonexistent_account(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)

        req = JournalEntryCreateRequest(
            description="Bad acct",
            lines=[
                ManualEntryItem(type=LineType.DR, account_name="Cash", amount=Decimal("100")),
                ManualEntryItem(type=LineType.CR, account_name="Fake", amount=Decimal("100")),
            ],
        )
        with pytest.raises(ValidationException):
            create_manual_journal_entry(db_session, req, user_id)


class TestGetJournalEntry:
    def test_get_with_lines(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        req = JournalEntryCreateRequest(
            description="Get test",
            lines=[
                ManualEntryItem(type=LineType.DR, account_name="Cash", amount=Decimal("50")),
                ManualEntryItem(type=LineType.CR, account_name="Revenue", amount=Decimal("50")),
            ],
        )
        je = create_manual_journal_entry(db_session, req, user_id)

        result = get_journal_entry(db_session, je.id)

        assert result.id == je.id
        lines = get_journal_entry_lines(db_session, je.id)
        assert len(lines) == 2

    def test_not_found(self, db_session):
        with pytest.raises(NotFoundException):
            get_journal_entry(db_session, __import__("uuid").uuid4())


class TestListJournalEntries:
    def test_list(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        for i in range(3):
            req = JournalEntryCreateRequest(
                description=f"JE_{i}",
                lines=[
                    ManualEntryItem(type=LineType.DR, account_name="Cash", amount=Decimal("10")),
                    ManualEntryItem(type=LineType.CR, account_name="Revenue", amount=Decimal("10")),
                ],
            )
            create_manual_journal_entry(db_session, req, user_id)

        results = get_journal_entries(db_session)
        assert len(results) == 3


class TestReverseJournalEntry:
    def test_success(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        AccountFactory.create(db_session, name="Expense", type=AccountType.EXPENSE)

        req = JournalEntryCreateRequest(
            description="Original",
            lines=[
                ManualEntryItem(type=LineType.DR, account_name="Expense", amount=Decimal("300")),
                ManualEntryItem(type=LineType.CR, account_name="Cash", amount=Decimal("300")),
            ],
        )
        original = create_manual_journal_entry(db_session, req, user_id)

        rev = reverse_journal_entry(db_session, original.id, "Reverse it", user_id)

        assert "Reverse it" in rev.description
        assert rev.reference == f"REV-{original.id}"

        rev_lines = get_journal_entry_lines(db_session, rev.id)
        assert len(rev_lines) == 2
        # CR on original becomes DR on reversal
        cr_line = [l for l in rev_lines if l.type == LineType.CR]
        dr_line = [l for l in rev_lines if l.type == LineType.DR]
        assert len(cr_line) == 1
        assert len(dr_line) == 1
        assert dr_line[0].amount == Decimal("300")
        assert cr_line[0].amount == Decimal("300")

    def test_not_found(self, db_session):
        user_id = __import__("uuid").uuid4()
        with pytest.raises(NotFoundException):
            reverse_journal_entry(db_session, __import__("uuid").uuid4(), "rev", user_id)
