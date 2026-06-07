import uuid

import pytest

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, ValidationException
from app.models.account import Account, AccountType
from app.models.action import Action
from app.models.action_version import ActionVersion
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition, VersionCreateRequest
from app.services.action_service import (
    activate_version,
    create_action,
    create_version,
    get_action,
    get_actions,
    get_active_version,
)
from tests.factories.account_factory import AccountFactory
from tests.factories.action_factory import ActionFactory
from tests.factories.action_version_factory import ActionVersionFactory


def _valid_def() -> ActionDefinition:
    return ActionDefinition(
        entries=[
            EntryDefinition(type="DR", account_name="TestCash", amount_expression="input.amount"),
            EntryDefinition(type="CR", account_name="TestRevenue", amount_expression="input.amount"),
        ]
    )


def _setup_accounts(db_session):
    AccountFactory.create(db_session, name="TestCash", type=AccountType.ASSET)
    AccountFactory.create(db_session, name="TestRevenue", type=AccountType.INCOME)


class TestCreateAction:
    def test_create_action_with_initial_version(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="TestAction", definition=_valid_def())

        action = create_action(db_session, req, user_id)

        assert action.name == "TestAction"
        assert action.created_by == user_id
        assert action.is_archived is False
        assert action.active_version_id is not None

        version = db_session.get(ActionVersion, action.active_version_id)
        assert version is not None
        assert version.version_number == 1
        assert version.is_active is True
        assert version.action_id == action.id

    def test_create_action_duplicate_name(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="DupAction", definition=_valid_def())
        create_action(db_session, req, user_id)

        with pytest.raises(ConflictException):
            create_action(db_session, req, user_id)

    def test_create_action_invalid_definition_missing_account(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        bad_def = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="NonExistent", amount_expression="100.00"),
                EntryDefinition(type="CR", account_name="TestRevenue", amount_expression="100.00"),
            ]
        )
        req = ActionCreateRequest(name="BadAction", definition=bad_def)

        with pytest.raises(ValidationException):
            create_action(db_session, req, user_id)


class TestGetAction:
    def test_get_action_success(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="GetAction", definition=_valid_def())
        action = create_action(db_session, req, user_id)

        # Create a second version
        v2_req = VersionCreateRequest(definition=_valid_def())
        create_version(db_session, action.id, v2_req)

        result = get_action(db_session, action.id)

        assert result.id == action.id
        assert result.name == "GetAction"

        versions = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionVersion)
            .where(ActionVersion.action_id == action.id)
            .order_by(__import__("sqlmodel", fromlist=["desc"]).desc(ActionVersion.version_number))
        ).all()
        assert len(versions) == 2

    def test_get_action_not_found(self, db_session):
        with pytest.raises(NotFoundException):
            get_action(db_session, uuid.uuid4())


class TestGetActions:
    def test_get_actions_default(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        for i in range(3):
            req = ActionCreateRequest(name=f"Action_{i}", definition=_valid_def())
            create_action(db_session, req, user_id)

        results = get_actions(db_session)
        assert len(results) == 3

    def test_get_actions_excludes_archived(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        for i in range(3):
            req = ActionCreateRequest(name=f"Act_{i}", definition=_valid_def())
            create_action(db_session, req, user_id)

        # Manually archive one
        action = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(Action).where(Action.name == "Act_0")
        ).first()
        action.is_archived = True
        db_session.add(action)
        db_session.commit()

        results = get_actions(db_session)
        assert len(results) == 2


class TestCreateVersion:
    def test_create_version_auto_increment(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="VersionTest", definition=_valid_def())
        action = create_action(db_session, req, user_id)

        v2_req = VersionCreateRequest(definition=_valid_def())
        v2 = create_version(db_session, action.id, v2_req)

        assert v2.action_id == action.id
        assert v2.version_number == 2
        assert v2.is_active is True

        db_session.refresh(action)
        assert action.active_version_id == v2.id

    def test_create_version_archived_action(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="ArchivedAction", definition=_valid_def())
        action = create_action(db_session, req, user_id)
        action.is_archived = True
        db_session.add(action)
        db_session.commit()

        v2_req = VersionCreateRequest(definition=_valid_def())

        with pytest.raises(BadRequestException):
            create_version(db_session, action.id, v2_req)


class TestGetActiveVersion:
    def test_get_active_version(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="ActiveVer", definition=_valid_def())
        action = create_action(db_session, req, user_id)

        version = get_active_version(db_session, action.id)

        assert version is not None
        assert version.version_number == 1
        assert version.is_active is True


class TestActivateVersion:
    def test_activate_version(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="ActivateTest", definition=_valid_def())
        action = create_action(db_session, req, user_id)

        v2_req = VersionCreateRequest(definition=_valid_def())
        v2 = create_version(db_session, action.id, v2_req)

        # At this point v2 is active, v1 is inactive
        # Reactivate v1
        v1 = db_session.exec(
            __import__("sqlmodel", fromlist=["select"]).select(ActionVersion)
            .where(ActionVersion.action_id == action.id, ActionVersion.version_number == 1)
        ).first()

        result = activate_version(db_session, action.id, v1.id)

        assert result.id == v1.id
        assert result.is_active is True

        db_session.refresh(v2)
        assert v2.is_active is False

    def test_activate_version_already_active(self, db_session):
        _setup_accounts(db_session)
        user_id = uuid.uuid4()
        req = ActionCreateRequest(name="AlreadyActive", definition=_valid_def())
        action = create_action(db_session, req, user_id)

        version = get_active_version(db_session, action.id)

        result = activate_version(db_session, action.id, version.id)

        assert result.id == version.id
        assert result.is_active is True
