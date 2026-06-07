from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, ValidationException
from app.models.account import AccountType
from app.schemas.reporting import FiscalPeriodCreateRequest
from app.services.period_service import (
    assert_period_open,
    close_period,
    create_period,
    list_periods,
    reopen_period,
)
from tests.factories.account_factory import AccountFactory


@pytest.fixture
def _user_id():
    return __import__("uuid").uuid4()


class TestCreatePeriod:
    def test_success(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="FY 2026 Q1",
            start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 3, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)
        assert period.name == "FY 2026 Q1"
        assert not period.is_closed

    def test_overlap(self, db_session, _user_id):
        req1 = FiscalPeriodCreateRequest(
            name="Q1",
            start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 3, 31, tzinfo=timezone.utc),
        )
        create_period(db_session, req1, _user_id)

        req2 = FiscalPeriodCreateRequest(
            name="Q1 Overlap",
            start_date=datetime(2026, 2, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 4, 30, tzinfo=timezone.utc),
        )
        with pytest.raises(ConflictException):
            create_period(db_session, req2, _user_id)

    def test_invalid_dates(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest.model_construct(
            name="Bad",
            start_date=datetime(2026, 6, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        with pytest.raises(ValidationException):
            create_period(db_session, req, _user_id)


class TestListPeriods:
    def test_list(self, db_session, _user_id):
        req1 = FiscalPeriodCreateRequest(
            name="P1",
            start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 3, 31, tzinfo=timezone.utc),
        )
        req2 = FiscalPeriodCreateRequest(
            name="P2",
            start_date=datetime(2026, 4, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 6, 30, tzinfo=timezone.utc),
        )
        create_period(db_session, req1, _user_id)
        create_period(db_session, req2, _user_id)

        periods = list_periods(db_session)
        assert len(periods) >= 2


class TestClosePeriod:
    def test_success(self, db_session, _user_id):
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        AccountFactory.create(db_session, name="Expense", type=AccountType.EXPENSE)

        # Seed a journal entry in the period
        from app.schemas.execution import JournalEntryCreateRequest, ManualEntryItem
        from app.services.journal_entry_service import create_manual_journal_entry
        je_req = JournalEntryCreateRequest(
            description="Test",
            lines=[
                ManualEntryItem(type="DR", account_name="Revenue", amount=Decimal("1000")),
                ManualEntryItem(type="CR", account_name="Cash", amount=Decimal("1000")),
            ],
        )
        create_manual_journal_entry(db_session, je_req, _user_id)

        req = FiscalPeriodCreateRequest(
            name="CloseTest",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2099, 12, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)

        period, je = close_period(db_session, period.id, _user_id)
        assert period.is_closed
        assert je is not None

    def test_already_closed(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="AlreadyClosed",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2020, 3, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)
        period.is_closed = True
        db_session.add(period)
        db_session.commit()

        with pytest.raises(BadRequestException):
            close_period(db_session, period.id, _user_id)

    def test_not_found(self, db_session, _user_id):
        with pytest.raises(NotFoundException):
            close_period(db_session, __import__("uuid").uuid4(), _user_id)


class TestReopenPeriod:
    def test_success(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="ReopenTest",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2020, 3, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)
        period.is_closed = True
        db_session.add(period)
        db_session.commit()

        period = reopen_period(db_session, period.id, _user_id)
        assert not period.is_closed

    def test_not_closed(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="NotClosed",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2020, 3, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)

        with pytest.raises(BadRequestException):
            reopen_period(db_session, period.id, _user_id)


class TestAssertPeriodOpen:
    def test_open_period_allows(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="Open",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2020, 3, 31, tzinfo=timezone.utc),
        )
        create_period(db_session, req, _user_id)

        # Should not raise
        assert_period_open(db_session, datetime(2020, 2, 1, tzinfo=timezone.utc))

    def test_closed_period_blocked(self, db_session, _user_id):
        req = FiscalPeriodCreateRequest(
            name="Closed",
            start_date=datetime(2020, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2020, 3, 31, tzinfo=timezone.utc),
        )
        period = create_period(db_session, req, _user_id)
        period.is_closed = True
        db_session.add(period)
        db_session.commit()

        with pytest.raises(BadRequestException):
            assert_period_open(db_session, datetime(2020, 2, 1, tzinfo=timezone.utc))
