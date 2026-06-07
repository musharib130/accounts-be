import uuid as uuid_lib

import pytest

from app.core.exceptions import ConflictException, NotFoundException
from app.models.account import AccountType
from app.models.user import User, UserRole
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.services.action_service import create_action
from app.services.password_service import hash_password
from app.services.permission_service import (
    check_permission,
    grant_permission,
    list_permissions,
    revoke_permission,
)
from tests.factories.account_factory import AccountFactory


@pytest.fixture
def _admin_user(db_session):
    admin = User(
        email="admin@test.local",
        username="admin_test",
        hashed_password=hash_password("Admin123!"),
        full_name="Admin",
        role=UserRole.ADMIN,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


@pytest.fixture
def _std_user(db_session):
    user = User(
        email="std@test.local",
        username="std_test",
        hashed_password=hash_password("User123!"),
        full_name="Standard",
        role=UserRole.STANDARD_USER,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def _action(db_session):
    AccountFactory.create(db_session, name="TestCash", type=AccountType.ASSET)
    AccountFactory.create(db_session, name="TestRevenue", type=AccountType.INCOME)
    defn = ActionDefinition(
        entries=[
            EntryDefinition(type="DR", account_name="TestCash", amount_expression="input.amount"),
            EntryDefinition(type="CR", account_name="TestRevenue", amount_expression="input.amount"),
        ]
    )
    action = create_action(db_session, ActionCreateRequest(name="PermTestAction", definition=defn), uuid_lib.uuid4())
    return action


class TestCheckPermission:
    def test_admin_always_allowed(self, db_session, _admin_user, _action):
        assert check_permission(db_session, _admin_user.id, _action.id) is True

    def test_standard_no_permission(self, db_session, _std_user, _action):
        assert check_permission(db_session, _std_user.id, _action.id) is False

    def test_standard_with_permission(self, db_session, _std_user, _action, _admin_user):
        grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        assert check_permission(db_session, _std_user.id, _action.id) is True

    def test_standard_revoked_permission(self, db_session, _std_user, _action, _admin_user):
        perm = grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        revoke_permission(db_session, perm.id)
        assert check_permission(db_session, _std_user.id, _action.id) is False


class TestGrantPermission:
    def test_success(self, db_session, _std_user, _action, _admin_user):
        perm = grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        assert perm.user_id == _std_user.id
        assert perm.action_id == _action.id
        assert perm.is_active is True

    def test_duplicate(self, db_session, _std_user, _action, _admin_user):
        grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        with pytest.raises(ConflictException):
            grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)

    def test_nonexistent_user(self, db_session, _action, _admin_user):
        with pytest.raises(NotFoundException):
            grant_permission(db_session, uuid_lib.uuid4(), _action.id, _admin_user.id)

    def test_nonexistent_action(self, db_session, _std_user, _admin_user):
        with pytest.raises(NotFoundException):
            grant_permission(db_session, _std_user.id, uuid_lib.uuid4(), _admin_user.id)


class TestRevokePermission:
    def test_success(self, db_session, _std_user, _action, _admin_user):
        perm = grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        revoke_permission(db_session, perm.id)
        db_session.refresh(perm)
        assert perm.is_active is False

    def test_not_found(self, db_session):
        with pytest.raises(NotFoundException):
            revoke_permission(db_session, uuid_lib.uuid4())

    def test_already_revoked(self, db_session, _std_user, _action, _admin_user):
        perm = grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        revoke_permission(db_session, perm.id)
        with pytest.raises(ConflictException):
            revoke_permission(db_session, perm.id)


class TestListPermissions:
    def test_list_all(self, db_session, _std_user, _action, _admin_user):
        grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        perms = list_permissions(db_session)
        assert len(perms) >= 1

    def test_filter_by_user(self, db_session, _std_user, _action, _admin_user):
        grant_permission(db_session, _std_user.id, _action.id, _admin_user.id)
        perms = list_permissions(db_session, user_id=_std_user.id)
        assert all(p.user_id == _std_user.id for p in perms)
