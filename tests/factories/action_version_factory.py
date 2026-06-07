import uuid
from datetime import datetime, timezone

from app.models.action_version import ActionVersion

from tests.factories.base import SQLModelFactory


def _valid_definition():
    return {
        "entries": [
            {"type": "DR", "account": "Kitchen Expense", "amount": "input.amount"},
            {"type": "CR", "account": "Petty Cash", "amount": "input.amount"},
        ]
    }


class ActionVersionFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> ActionVersion:
        defaults = dict(
            id=uuid.uuid4(),
            action_id=uuid.uuid4(),
            version_number=1,
            definition_json=_valid_definition(),
            is_active=False,
            created_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return ActionVersion(**defaults)
