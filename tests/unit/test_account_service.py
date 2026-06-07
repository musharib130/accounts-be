import uuid

import pytest

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException
from app.models.account import Account, AccountType
from app.services.account_service import (
    activate_account,
    create_account,
    deactivate_account,
    get_account,
    get_account_children,
    get_accounts,
    update_account,
)
from tests.factories.account_factory import AccountFactory


# ---------------------------------------------------------------------------
# create_account
# ---------------------------------------------------------------------------
class TestCreateAccount:
    def test_create_account_success(self, db_session):
        from app.schemas.account import AccountCreateRequest

        request = AccountCreateRequest(name="Cash", type=AccountType.ASSET)
        result = create_account(db_session, request, uuid.uuid4())

        assert result.name == "Cash"
        assert result.type == AccountType.ASSET
        assert result.parent_id is None
        assert result.is_active is True
        assert result.id is not None

    def test_create_account_duplicate_name(self, db_session):
        from app.schemas.account import AccountCreateRequest

        request = AccountCreateRequest(name="UniqueAccount", type=AccountType.ASSET)
        create_account(db_session, request, uuid.uuid4())

        with pytest.raises(ConflictException):
            create_account(db_session, request, uuid.uuid4())

    def test_create_account_with_valid_parent(self, db_session):
        from app.schemas.account import AccountCreateRequest

        parent = AccountFactory.create(db_session, name="Parent", type=AccountType.ASSET)

        child_req = AccountCreateRequest(name="Child", type=AccountType.ASSET, parent_id=parent.id)
        child = create_account(db_session, child_req, uuid.uuid4())

        assert child.parent_id == parent.id

    def test_create_account_invalid_parent(self, db_session):
        from app.schemas.account import AccountCreateRequest

        bad_id = uuid.uuid4()
        request = AccountCreateRequest(name="Orphan", type=AccountType.ASSET, parent_id=bad_id)

        with pytest.raises(NotFoundException):
            create_account(db_session, request, uuid.uuid4())

    def test_create_account_circular_parent(self, db_session):
        from app.schemas.account import AccountCreateRequest, AccountUpdateRequest

        request = AccountCreateRequest(name="SelfRef", type=AccountType.ASSET)
        account = create_account(db_session, request, uuid.uuid4())

        with pytest.raises(BadRequestException):
            update_account(db_session, account.id, AccountUpdateRequest(parent_id=account.id))


# ---------------------------------------------------------------------------
# get_account
# ---------------------------------------------------------------------------
class TestGetAccount:
    def test_get_account_success(self, db_session):
        account = AccountFactory.create(db_session, name="TestGet")

        result = get_account(db_session, account.id)

        assert result.id == account.id
        assert result.name == "TestGet"

    def test_get_account_not_found(self, db_session):
        with pytest.raises(NotFoundException):
            get_account(db_session, uuid.uuid4())


# ---------------------------------------------------------------------------
# get_accounts
# ---------------------------------------------------------------------------
class TestGetAccounts:
    def test_get_accounts_default(self, db_session):
        AccountFactory.create(db_session, name="A")
        AccountFactory.create(db_session, name="B")
        AccountFactory.create(db_session, name="C")

        results = get_accounts(db_session)

        assert len(results) == 3

    def test_get_accounts_excludes_inactive(self, db_session):
        AccountFactory.create(db_session, name="ActiveA")
        AccountFactory.create(db_session, name="ActiveB")
        AccountFactory.create(db_session, name="Inactive", is_active=False)

        results = get_accounts(db_session)

        assert len(results) == 2

    def test_get_accounts_include_inactive(self, db_session):
        AccountFactory.create(db_session, name="ActiveA")
        AccountFactory.create(db_session, name="Inactive", is_active=False)

        results = get_accounts(db_session, include_inactive=True)

        assert len(results) == 2

    def test_get_accounts_filter_by_type(self, db_session):
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)

        results = get_accounts(db_session, account_type=AccountType.ASSET)

        assert len(results) == 1
        assert results[0].name == "Cash"

    def test_get_accounts_pagination(self, db_session):
        for i in range(5):
            AccountFactory.create(db_session, name=f"Account_{i}")

        results = get_accounts(db_session, skip=2, limit=2)

        assert len(results) == 2


# ---------------------------------------------------------------------------
# get_account_children
# ---------------------------------------------------------------------------
class TestGetAccountChildren:
    def test_get_children(self, db_session):
        parent = AccountFactory.create(db_session, name="Parent")
        child1 = AccountFactory.create(db_session, name="Child1", parent_id=parent.id)
        child2 = AccountFactory.create(db_session, name="Child2", parent_id=parent.id)

        children = get_account_children(db_session, parent.id)

        assert len(children) == 2
        child_ids = [c.id for c in children]
        assert child1.id in child_ids
        assert child2.id in child_ids


# ---------------------------------------------------------------------------
# update_account
# ---------------------------------------------------------------------------
class TestUpdateAccount:
    def test_update_account_name(self, db_session):
        from app.schemas.account import AccountUpdateRequest

        account = AccountFactory.create(db_session, name="OldName")

        request = AccountUpdateRequest(name="NewName")
        result = update_account(db_session, account.id, request)

        assert result.name == "NewName"

    def test_update_account_duplicate_name(self, db_session):
        from app.schemas.account import AccountUpdateRequest

        AccountFactory.create(db_session, name="Existing")
        account = AccountFactory.create(db_session, name="ToUpdate")

        request = AccountUpdateRequest(name="Existing")
        with pytest.raises(ConflictException):
            update_account(db_session, account.id, request)

    def test_update_account_parent(self, db_session):
        from app.schemas.account import AccountUpdateRequest

        parent = AccountFactory.create(db_session, name="Parent")
        child = AccountFactory.create(db_session, name="Child")

        request = AccountUpdateRequest(parent_id=parent.id)
        result = update_account(db_session, child.id, request)

        assert result.parent_id == parent.id

    def test_update_account_circular_parent(self, db_session):
        from app.schemas.account import AccountUpdateRequest

        a = AccountFactory.create(db_session, name="A")
        b = AccountFactory.create(db_session, name="B")
        # B -> A
        update_account(db_session, b.id, AccountUpdateRequest(parent_id=a.id))

        # Now try A -> B (would create cycle)
        request = AccountUpdateRequest(parent_id=b.id)
        with pytest.raises(BadRequestException):
            update_account(db_session, a.id, request)

    def test_update_account_clear_parent(self, db_session):
        from app.schemas.account import AccountUpdateRequest

        parent = AccountFactory.create(db_session, name="Parent")
        child = AccountFactory.create(db_session, name="Child", parent_id=parent.id)

        request = AccountUpdateRequest(parent_id=None)
        result = update_account(db_session, child.id, request)

        assert result.parent_id is None


# ---------------------------------------------------------------------------
# deactivate_account
# ---------------------------------------------------------------------------
class TestDeactivateAccount:
    def test_deactivate_account(self, db_session):
        account = AccountFactory.create(db_session, name="ToDeactivate")

        result = deactivate_account(db_session, account.id)

        assert result.is_active is False

    def test_deactivate_already_inactive(self, db_session):
        account = AccountFactory.create(db_session, name="AlreadyInactive", is_active=False)

        with pytest.raises(BadRequestException):
            deactivate_account(db_session, account.id)


# ---------------------------------------------------------------------------
# activate_account
# ---------------------------------------------------------------------------
class TestActivateAccount:
    def test_activate_account(self, db_session):
        account = AccountFactory.create(db_session, name="ToActivate", is_active=False)

        result = activate_account(db_session, account.id)

        assert result.is_active is True

    def test_activate_already_active(self, db_session):
        account = AccountFactory.create(db_session, name="AlreadyActive")

        with pytest.raises(BadRequestException):
            activate_account(db_session, account.id)
