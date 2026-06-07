import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.account import AccountType

from tests.factories.account_factory import AccountFactory


class TestAccountModel:
    def test_account_creation(self):
        uid = uuid.uuid4()
        acc = AccountFactory.build(id=uid, name="Cash")
        assert acc.id == uid
        assert acc.name == "Cash"
        assert acc.type == AccountType.ASSET
        assert isinstance(acc.id, uuid.UUID)

    def test_default_is_active(self):
        acc = AccountFactory.build()
        assert acc.is_active is True

    def test_name_unique_constraint(self, db_session):
        name = f"Account_{uuid.uuid4().hex[:8]}"
        AccountFactory.create(db_session, name=name)
        with pytest.raises(IntegrityError):
            AccountFactory.create(db_session, name=name)

    def test_parent_id_nullable(self):
        acc = AccountFactory.build(parent_id=None)
        assert acc.parent_id is None

    def test_with_parent(self, db_session):
        parent = AccountFactory.create(db_session)
        child = AccountFactory.create(db_session, parent_id=parent.id)
        assert child.parent_id == parent.id

    def test_type_assignment(self):
        for atype in AccountType:
            acc = AccountFactory.build(type=atype)
            assert acc.type == atype
