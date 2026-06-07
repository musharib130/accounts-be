import uuid

import pytest

from app.core.exceptions import NotFoundException
from app.models.account import AccountType
from app.models.action_log import ActionLog, LogStatus
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.services.action_log_service import get_action_log, get_action_logs
from app.services.action_service import create_action
from app.services.execution_engine import execute_action
from tests.factories.account_factory import AccountFactory


from app.models.user import User, UserRole as UserRoleEnum
from app.services.password_service import hash_password


def _make_admin(db_session, user_id):
    existing = db_session.get(User, user_id)
    if existing:
        return existing
    admin = User(
        id=user_id,
        email=f"{user_id}@test.local",
        username=f"admin_{uuid.uuid4().hex[:8]}",
        hashed_password=hash_password("Test123!"),
        full_name="Test Admin",
        role=UserRoleEnum.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()
    return admin


class TestGetActionLogs:
    def test_list_default(self, db_session):
        user_id = uuid.uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="LogTest", definition=defn), user_id)
        execute_action(db_session, action.id, {"amount": __import__("decimal").Decimal("10")}, user_id)
        execute_action(db_session, action.id, {"amount": __import__("decimal").Decimal("20")}, user_id)

        logs = get_action_logs(db_session)
        assert len(logs) == 2

    def test_filter_by_action(self, db_session):
        user_id = uuid.uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        a1 = create_action(db_session, ActionCreateRequest(name="ActionA", definition=defn), user_id)
        a2 = create_action(db_session, ActionCreateRequest(name="ActionB", definition=defn), user_id)

        execute_action(db_session, a1.id, {"amount": __import__("decimal").Decimal("10")}, user_id)
        execute_action(db_session, a2.id, {"amount": __import__("decimal").Decimal("20")}, user_id)

        logs = get_action_logs(db_session, action_id=a1.id)
        assert len(logs) == 1
        assert logs[0].action_id == a1.id

    def test_filter_by_user(self, db_session):
        user_a = uuid.uuid4()
        user_b = uuid.uuid4()
        _make_admin(db_session, user_a)
        _make_admin(db_session, user_b)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="UserFilter", definition=defn), user_a)

        execute_action(db_session, action.id, {"amount": __import__("decimal").Decimal("10")}, user_a)
        execute_action(db_session, action.id, {"amount": __import__("decimal").Decimal("20")}, user_b)

        logs = get_action_logs(db_session, triggered_by=user_a)
        assert len(logs) == 1
        assert logs[0].triggered_by == user_a


class TestGetActionLog:
    def test_success(self, db_session):
        user_id = uuid.uuid4()
        _make_admin(db_session, user_id)
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="LogGet", definition=defn), user_id)
        execute_action(db_session, action.id, {"amount": __import__("decimal").Decimal("10")}, user_id)

        all_logs = get_action_logs(db_session)
        log = get_action_log(db_session, all_logs[0].id)
        assert log.id == all_logs[0].id

    def test_not_found(self, db_session):
        with pytest.raises(NotFoundException):
            get_action_log(db_session, uuid.uuid4())
