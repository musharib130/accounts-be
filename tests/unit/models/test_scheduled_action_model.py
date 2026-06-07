import uuid

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.scheduled_action import ScheduleType

from tests.factories.scheduled_action_factory import ScheduledActionFactory


class TestScheduledActionModel:
    def test_scheduled_action_creation(self):
        uid = uuid.uuid4()
        sa = ScheduledActionFactory.build(id=uid)
        assert sa.id == uid
        assert isinstance(sa.id, uuid.UUID)

    def test_default_is_active(self):
        sa = ScheduledActionFactory.build()
        assert sa.is_active is True

    def test_cron_type_valid(self):
        sa = ScheduledActionFactory.build(schedule_type=ScheduleType.CRON)
        assert sa.schedule_type == ScheduleType.CRON

    def test_interval_type_valid(self):
        sa = ScheduledActionFactory.build(schedule_type=ScheduleType.INTERVAL)
        assert sa.schedule_type == ScheduleType.INTERVAL

    def test_one_time_type_valid(self):
        sa = ScheduledActionFactory.build(schedule_type=ScheduleType.ONE_TIME)
        assert sa.schedule_type == ScheduleType.ONE_TIME

    def test_dates_optional(self):
        sa = ScheduledActionFactory.build(start_date=None, end_date=None)
        assert sa.start_date is None
        assert sa.end_date is None

    def test_input_payload_default_empty(self):
        sa = ScheduledActionFactory.build()
        assert sa.input_payload == {}

    def test_action_id_required(self, db_session):
        with pytest.raises(IntegrityError):
            sa = ScheduledActionFactory.build(action_id=None)
            db_session.add(sa)
            db_session.commit()

    def test_schedule_value_required(self, db_session):
        with pytest.raises(IntegrityError):
            sa = ScheduledActionFactory.build(schedule_value=None)
            db_session.add(sa)
            db_session.commit()
