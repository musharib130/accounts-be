from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.models.account import AccountType
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.schemas.reporting import FiscalPeriodCreateRequest
from app.services.action_service import create_action
from app.services.execution_engine import execute_action
from app.services.journal_entry_service import create_manual_journal_entry
from app.services.reporting_service import (
    balance_sheet,
    cashflow,
    income_statement,
    to_csv,
    trial_balance,
)
from tests.factories.account_factory import AccountFactory


@pytest.fixture
def _seed_executed_action(db_session):
    """Helper: create cash + revenue accounts, execute a basic action."""
    import uuid as uuid_lib
    from app.models.user import User, UserRole
    from app.services.password_service import hash_password

    user_id = uuid_lib.uuid4()
    admin = User(
        id=user_id,
        email=f"{user_id}@test.local",
        username=f"seed_admin_{uuid_lib.uuid4().hex[:8]}",
        hashed_password=hash_password("Test123!"),
        full_name="Seed Admin",
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()

    AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
    AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
    AccountFactory.create(db_session, name="Expense", type=AccountType.EXPENSE)
    AccountFactory.create(db_session, name="Loan", type=AccountType.LIABILITY)
    AccountFactory.create(db_session, name="Equity", type=AccountType.EQUITY)

    defn = ActionDefinition(
        entries=[
            EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
            EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
        ]
    )
    action = create_action(db_session, ActionCreateRequest(name="SeedAction", definition=defn), user_id)
    execute_action(db_session, action.id, {"amount": Decimal("500")}, user_id)

    # Also a manual expense entry
    from app.schemas.execution import JournalEntryCreateRequest, ManualEntryItem
    expense_req = JournalEntryCreateRequest(
        description="Expense entry",
        lines=[
            ManualEntryItem(type="DR", account_name="Expense", amount=Decimal("200")),
            ManualEntryItem(type="CR", account_name="Cash", amount=Decimal("200")),
        ],
    )
    create_manual_journal_entry(db_session, expense_req, user_id)

    return user_id


class TestTrialBalance:
    def test_trial_balance(self, db_session, _seed_executed_action):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2099, 12, 31, tzinfo=timezone.utc)
        result = trial_balance(db_session, start, end)
        assert len(result.rows) >= 3
        total_dr = sum(r.total_dr for r in result.rows)
        total_cr = sum(r.total_cr for r in result.rows)
        assert total_dr == total_cr

    def test_trial_balance_empty_range(self, db_session):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2020, 1, 2, tzinfo=timezone.utc)
        result = trial_balance(db_session, start, end)
        assert len(result.rows) == 0


class TestIncomeStatement:
    def test_income_statement(self, db_session, _seed_executed_action):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2099, 12, 31, tzinfo=timezone.utc)
        result = income_statement(db_session, start, end)
        assert result.total_income == Decimal("500")
        assert result.total_expense == Decimal("200")
        assert result.net_income == Decimal("300")

    def test_income_statement_no_entries(self, db_session):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2020, 1, 2, tzinfo=timezone.utc)
        result = income_statement(db_session, start, end)
        assert result.total_income == Decimal("0")
        assert result.total_expense == Decimal("0")
        assert result.net_income == Decimal("0")


class TestBalanceSheet:
    def test_balance_sheet(self, db_session, _seed_executed_action):
        as_of = datetime(2099, 12, 31, tzinfo=timezone.utc)
        result = balance_sheet(db_session, as_of)
        # Cash(DR=500-200=300), Revenue not on BS, Expense not on BS, Loan(0), Equity(0)
        assert result.total_assets >= Decimal("300")
        assert result.total_liabilities == Decimal("0")
        assert result.total_equity == Decimal("0")


class TestCashFlow:
    def test_cashflow(self, db_session, _seed_executed_action):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2099, 12, 31, tzinfo=timezone.utc)
        result = cashflow(db_session, start, end)
        # Cash DR
        assert result.total_inflow >= Decimal("500")
        # Cash CR
        assert result.total_outflow >= Decimal("200")
        assert result.net_change >= Decimal("300")

    def test_cashflow_no_cash_accounts(self, db_session):
        start = datetime(2020, 1, 1, tzinfo=timezone.utc)
        end = datetime(2099, 12, 31, tzinfo=timezone.utc)
        result = cashflow(db_session, start, end)
        assert result.total_inflow == Decimal("0")
        assert result.total_outflow == Decimal("0")


class TestCsvExport:
    def test_csv_export(self):
        from app.schemas.reporting import TrialBalanceRow
        rows = [
            TrialBalanceRow(account_id=__import__("uuid").uuid4(), account_name="Cash", account_type="asset", total_dr=Decimal("100"), total_cr=Decimal("0"), balance=Decimal("100")),
        ]
        csv_str = to_csv(rows, ["account_name", "account_type", "total_dr", "balance"])
        assert "account_name" in csv_str
        assert "Cash" in csv_str
        assert "100" in csv_str
