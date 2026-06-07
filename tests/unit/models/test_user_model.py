import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.user import UserRole

from tests.factories.user_factory import UserFactory


class TestUserModel:
    def test_user_creation(self):
        uid = uuid.uuid4()
        user = UserFactory.build(id=uid, email="test@example.com", username="testuser")
        assert user.id == uid
        assert user.email == "test@example.com"
        assert user.username == "testuser"
        assert user.full_name == "Test User"
        assert isinstance(user.id, uuid.UUID)

    def test_default_role(self):
        user = UserFactory.build()
        assert user.role == UserRole.STANDARD_USER

    def test_default_is_active(self):
        user = UserFactory.build()
        assert user.is_active is True

    def test_email_unique_constraint(self, db_session):
        email = f"unique_{uuid.uuid4().hex[:8]}@example.com"
        UserFactory.create(db_session, email=email)
        with pytest.raises(IntegrityError):
            UserFactory.create(db_session, email=email)

    def test_username_unique_constraint(self, db_session):
        username = f"user_{uuid.uuid4().hex[:8]}"
        UserFactory.create(db_session, username=username)
        with pytest.raises(IntegrityError):
            UserFactory.create(db_session, username=username)

    def test_null_email_raises(self, db_session):
        with pytest.raises(IntegrityError):
            user = UserFactory.build(email=None)
            db_session.add(user)
            db_session.commit()

    def test_null_username_raises(self, db_session):
        with pytest.raises(IntegrityError):
            user = UserFactory.build(username=None)
            db_session.add(user)
            db_session.commit()

    def test_null_hashed_password_raises(self, db_session):
        with pytest.raises(IntegrityError):
            user = UserFactory.build(hashed_password=None)
            db_session.add(user)
            db_session.commit()

    def test_null_full_name_raises(self, db_session):
        with pytest.raises(IntegrityError):
            user = UserFactory.build(full_name=None)
            db_session.add(user)
            db_session.commit()
