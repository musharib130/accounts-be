from decimal import Decimal

import pytest

from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException, ValidationException
from app.models.account import AccountType
from app.models.action_log import ActionLog, LogStatus
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.schemas.action import VersionCreateRequest
from app.services.action_service import create_action, create_version
from app.services.execution_engine import execute_action, execute_dry_run, resolve_amount
from tests.factories.account_factory import AccountFactory
from tests.factories.action_factory import ActionFactory


def _make_admin(db_session, user_id):
    from app.models.user import User, UserRole
    from app.services.password_service import hash_password
    existing = db_session.get(User, user_id)
    if existing:
        return
    admin = User(
        id=user_id,
        email=f"{user_id}@test.local",
        username=f"admin_{user_id.hex[:8]}",
        hashed_password=hash_password("Test123!"),
        full_name="Test Admin",
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()


def _setup_action(db_session, name: str = "TestExec", **overrides) -> tuple:
    """Create cash + revenue accounts and an action with admin user. Returns (action, user_id)."""
    import uuid
    from app.models.user import User, UserRole
    from app.services.password_service import hash_password

    user_id = overrides.get("user_id", uuid.uuid4())
    existing = db_session.get(User, user_id)
    if not existing:
        admin = User(
            id=user_id,
            email=f"{user_id}@test.local",
            username=f"user_{uuid.uuid4().hex[:8]}",
            hashed_password=hash_password("Test123!"),
            full_name="Test Admin",
            role=UserRole.ADMIN,
        )
        db_session.add(admin)
        db_session.commit()

    AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
    AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

    defn = ActionDefinition(
        entries=[
            EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
            EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
        ]
    )
    req = ActionCreateRequest(name=name, definition=defn)
    action = create_action(db_session, req, user_id)
    return action, user_id


class TestResolveAmount:
    def test_literal(self):
        assert resolve_amount("100.00", {}) == Decimal("100.00")

    def test_input_field(self):
        assert resolve_amount("input.amount", {"amount": Decimal("50")}) == Decimal("50")

    def test_multiplied(self):
        result = resolve_amount("input.hours * 50", {"hours": Decimal("10")})
        assert result == Decimal("500")

    def test_missing_field(self):
        with pytest.raises(BadRequestException):
            resolve_amount("input.missing", {})


class TestExecuteAction:
    def test_success(self, db_session):
        action, user_id = _setup_action(db_session)
        input_data = {"amount": Decimal("100")}

        je = execute_action(db_session, action.id, input_data, user_id)

        assert je.description == "Action: TestExec"
        assert je.created_by == user_id

        lines = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(TransactionLine)
            .where(TransactionLine.journal_entry_id == je.id)
        ).all()
        assert len(lines) == 2
        dr = [l for l in lines if l.type == LineType.DR][0]
        cr = [l for l in lines if l.type == LineType.CR][0]
        assert dr.amount == Decimal("100")
        assert cr.amount == Decimal("100")

        log = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionLog)
            .where(ActionLog.journal_entry_id == je.id)
        ).first()
        assert log is not None
        assert log.status == LogStatus.SUCCESS

    def test_missing_input_field(self, db_session):
        action, user_id = _setup_action(db_session)
        with pytest.raises(BadRequestException):
            execute_action(db_session, action.id, {}, user_id)

    def test_imbalanced(self, db_session):
        user_id = __import__("uuid").uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        imbalanced_def = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.a"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.b"),
            ]
        )
        req = ActionCreateRequest(name="Imbalanced", definition=imbalanced_def)
        action = create_action(db_session, req, user_id)

        with pytest.raises(BadRequestException):
            execute_action(db_session, action.id, {"a": Decimal("100"), "b": Decimal("50")}, user_id)

    def test_nonexistent_account(self, db_session):
        user_id = __import__("uuid").uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        acct = AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        req = ActionCreateRequest(name="MissingAcct", definition=defn)
        action = create_action(db_session, req, user_id)

        db_session.delete(acct)
        db_session.commit()

        with pytest.raises(ValidationException):
            execute_action(db_session, action.id, {"amount": Decimal("100")}, user_id)

    def test_inactive_account(self, db_session):
        user_id = __import__("uuid").uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        acct = AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        req = ActionCreateRequest(name="InactiveAcct", definition=defn)
        action = create_action(db_session, req, user_id)

        acct.is_active = False
        db_session.add(acct)
        db_session.commit()

        with pytest.raises(ValidationException):
            execute_action(db_session, action.id, {"amount": Decimal("100")}, user_id)

    def test_archived_action(self, db_session):
        action, user_id = _setup_action(db_session)
        action.is_archived = True
        db_session.add(action)
        db_session.commit()

        with pytest.raises(BadRequestException):
            execute_action(db_session, action.id, {"amount": Decimal("100")}, user_id)

    def test_no_active_version(self, db_session):
        user_id = __import__("uuid").uuid4()
        _make_admin(db_session, user_id)
        action = ActionFactory.create(db_session, name="NoVer", created_by=user_id)

        with pytest.raises(BadRequestException):
            execute_action(db_session, action.id, {"amount": Decimal("100")}, user_id)

    def test_dry_run(self, db_session):
        action, user_id = _setup_action(db_session)
        input_data = {"amount": Decimal("100")}

        je = execute_dry_run(db_session, action.id, input_data, user_id)

        assert je.description == "Action: TestExec"
        assert je.created_by == user_id

        log_count = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionLog)
        ).all()
        assert len(log_count) == 0

        je_count = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(JournalEntry)
        ).all()
        assert len(je_count) == 0

    def test_idempotency_replay(self, db_session):
        action, user_id = _setup_action(db_session)
        input_data = {"amount": Decimal("100")}

        je1 = execute_action(db_session, action.id, input_data, user_id, idempotency_key="key1")
        je2 = execute_action(db_session, action.id, input_data, user_id, idempotency_key="key1")

        assert je1.id == je2.id

        all_logs = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionLog)
        ).all()
        assert len(all_logs) == 1

    def test_idempotency_different_keys(self, db_session):
        action, user_id = _setup_action(db_session)
        input_data = {"amount": Decimal("100")}

        je1 = execute_action(db_session, action.id, input_data, user_id, idempotency_key="keyA")
        je2 = execute_action(db_session, action.id, input_data, user_id, idempotency_key="keyB")

        assert je1.id != je2.id

    def test_multiplied_expression(self, db_session):
        user_id = __import__("uuid").uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.hours * 50"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.hours * 50"),
            ]
        )
        req = ActionCreateRequest(name="MulTest", definition=defn)
        action = create_action(db_session, req, user_id)

        je = execute_action(db_session, action.id, {"hours": Decimal("10")}, user_id)

        lines = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(TransactionLine)
            .where(TransactionLine.journal_entry_id == je.id)
        ).all()
        assert lines[0].amount == Decimal("500")
        assert lines[1].amount == Decimal("500")
