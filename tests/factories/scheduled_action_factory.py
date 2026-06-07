import uuid
from datetime import datetime, timezone

from app.models.scheduled_action import ScheduleType, ScheduledAction

from tests.factories.base import SQLModelFactory


class ScheduledActionFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> ScheduledAction:
        defaults = dict(
            id=uuid.uuid4(),
            action_id=uuid.uuid4(),
            schedule_type=ScheduleType.CRON,
            schedule_value="0 9 * * 1",
            input_payload={},
            is_active=True,
            start_date=None,
            end_date=None,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return ScheduledAction(**defaults)
