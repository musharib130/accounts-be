import uuid
from datetime import datetime, timezone

from app.models.action_log import ActionLog, LogStatus

from tests.factories.base import SQLModelFactory


class ActionLogFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> ActionLog:
        defaults = dict(
            id=uuid.uuid4(),
            action_id=uuid.uuid4(),
            action_version_id=uuid.uuid4(),
            journal_entry_id=None,
            triggered_by=uuid.uuid4(),
            idempotency_key=None,
            status=LogStatus.PENDING,
            error_message=None,
            metadata_=None,
            created_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return ActionLog(**defaults)
