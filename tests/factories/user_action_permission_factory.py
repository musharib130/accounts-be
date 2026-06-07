import uuid
from datetime import datetime, timezone

from app.models.user_action_permission import UserActionPermission

from tests.factories.base import SQLModelFactory


class UserActionPermissionFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> UserActionPermission:
        defaults = dict(
            id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            action_id=uuid.uuid4(),
            is_active=True,
            granted_by=uuid.uuid4(),
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return UserActionPermission(**defaults)
