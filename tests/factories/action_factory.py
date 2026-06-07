import uuid
from datetime import datetime, timezone

from app.models.action import Action

from tests.factories.base import SQLModelFactory


class ActionFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> Action:
        suffix = uuid.uuid4().hex[:8]
        defaults = dict(
            id=uuid.uuid4(),
            name=f"Action_{suffix}",
            description=None,
            created_by=uuid.uuid4(),
            active_version_id=None,
            is_archived=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return Action(**defaults)
