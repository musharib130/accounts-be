import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.action_log import LogStatus

from tests.factories.action_log_factory import ActionLogFactory


class TestActionLogModel:
    def test_action_log_creation(self):
        uid = uuid.uuid4()
        al = ActionLogFactory.build(id=uid)
        assert al.id == uid
        assert isinstance(al.id, uuid.UUID)

    def test_default_status_pending(self):
        al = ActionLogFactory.build()
        assert al.status == LogStatus.PENDING

    def test_status_success(self):
        al = ActionLogFactory.build(status=LogStatus.SUCCESS)
        assert al.status == LogStatus.SUCCESS

    def test_status_failure(self):
        al = ActionLogFactory.build(status=LogStatus.FAILURE)
        assert al.status == LogStatus.FAILURE

    def test_idempotency_key_unique(self, db_session):
        key = f"key_{uuid.uuid4().hex[:8]}"
        ActionLogFactory.create(db_session, idempotency_key=key)
        with pytest.raises(IntegrityError):
            ActionLogFactory.create(db_session, idempotency_key=key)

    def test_idempotency_key_optional(self):
        al = ActionLogFactory.build(idempotency_key=None)
        assert al.idempotency_key is None

    def test_journal_entry_nullable(self):
        al = ActionLogFactory.build(journal_entry_id=None)
        assert al.journal_entry_id is None

    def test_error_message_optional(self):
        al = ActionLogFactory.build(error_message=None)
        assert al.error_message is None
        al2 = ActionLogFactory.build(error_message="Something failed")
        assert al2.error_message == "Something failed"

    def test_metadata_optional(self):
        al = ActionLogFactory.build(metadata_=None)
        assert al.metadata_ is None
        al2 = ActionLogFactory.build(metadata_={"key": "value"})
        assert al2.metadata_ == {"key": "value"}
