import uuid
from datetime import datetime, timezone

from app.models.account import Account, AccountType

from tests.factories.base import SQLModelFactory


class AccountFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> Account:
        suffix = uuid.uuid4().hex[:8]
        defaults = dict(
            id=uuid.uuid4(),
            name=f"Account_{suffix}",
            type=AccountType.ASSET,
            parent_id=None,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return Account(**defaults)
