import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.action import Action

from tests.factories.action_factory import ActionFactory
from tests.factories.user_factory import UserFactory


class TestActionModel:
    def test_action_creation(self):
        uid = uuid.uuid4()
        action = ActionFactory.build(id=uid, name="Test Action")
        assert action.id == uid
        assert action.name == "Test Action"
        assert isinstance(action.id, uuid.UUID)

    def test_default_is_archived(self):
        action = ActionFactory.build()
        assert action.is_archived is False

    def test_name_unique_constraint(self, db_session):
        name = f"Action_{uuid.uuid4().hex[:8]}"
        ActionFactory.create(db_session, name=name)
        with pytest.raises(IntegrityError):
            ActionFactory.create(db_session, name=name)

    def test_active_version_nullable(self):
        action = ActionFactory.build(active_version_id=None)
        assert action.active_version_id is None

    def test_created_by_required(self, db_session):
        with pytest.raises(IntegrityError):
            action = ActionFactory.build(created_by=None)
            db_session.add(action)
            db_session.commit()

    def test_description_optional(self):
        action = ActionFactory.build(description=None)
        assert action.description is None
        action2 = ActionFactory.build(description="Some description")
        assert action2.description == "Some description"
