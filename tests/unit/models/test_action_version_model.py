import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.action_version import ActionVersion

from tests.factories.action_version_factory import ActionVersionFactory


class TestActionVersionModel:
    def test_action_version_creation(self):
        uid = uuid.uuid4()
        av = ActionVersionFactory.build(id=uid, version_number=1)
        assert av.id == uid
        assert av.version_number == 1
        assert isinstance(av.id, uuid.UUID)

    def test_version_number_default(self):
        av = ActionVersionFactory.build()
        assert av.version_number >= 1

    def test_default_is_active_false(self):
        av = ActionVersionFactory.build()
        assert av.is_active is False

    def test_unique_per_action_constraint(self, db_session):
        action_id = uuid.uuid4()
        ActionVersionFactory.create(db_session, action_id=action_id, version_number=1)
        with pytest.raises(IntegrityError):
            ActionVersionFactory.create(db_session, action_id=action_id, version_number=1)

    def test_different_versions_same_action_ok(self, db_session):
        action_id = uuid.uuid4()
        v1 = ActionVersionFactory.create(db_session, action_id=action_id, version_number=1)
        v2 = ActionVersionFactory.create(db_session, action_id=action_id, version_number=2)
        assert v1.id != v2.id

    def test_definition_json_stored_as_dict(self):
        av = ActionVersionFactory.build()
        assert isinstance(av.definition_json, dict)
        assert "entries" in av.definition_json

    def test_action_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            av = ActionVersionFactory.build(action_id=None)
            db_session.add(av)
            db_session.commit()

    def test_version_number_required(self, db_session):
        with pytest.raises(IntegrityError):
            av = ActionVersionFactory.build(version_number=None)
            db_session.add(av)
            db_session.commit()
