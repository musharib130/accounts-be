import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from tests.factories.user_action_permission_factory import UserActionPermissionFactory


class TestUserActionPermissionModel:
    def test_permission_creation(self):
        uid = uuid.uuid4()
        perm = UserActionPermissionFactory.build(id=uid)
        assert perm.id == uid
        assert isinstance(perm.id, uuid.UUID)

    def test_unique_user_action_pair(self, db_session):
        user_id = uuid.uuid4()
        action_id = uuid.uuid4()
        UserActionPermissionFactory.create(db_session, user_id=user_id, action_id=action_id)
        with pytest.raises(IntegrityError):
            UserActionPermissionFactory.create(db_session, user_id=user_id, action_id=action_id)

    def test_same_user_different_actions_ok(self, db_session):
        user_id = uuid.uuid4()
        a1 = UserActionPermissionFactory.create(db_session, user_id=user_id, action_id=uuid.uuid4())
        a2 = UserActionPermissionFactory.create(db_session, user_id=user_id, action_id=uuid.uuid4())
        assert a1.id != a2.id

    def test_user_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            perm = UserActionPermissionFactory.build(user_id=None)
            db_session.add(perm)
            db_session.commit()

    def test_action_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            perm = UserActionPermissionFactory.build(action_id=None)
            db_session.add(perm)
            db_session.commit()
