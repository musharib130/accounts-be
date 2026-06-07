from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.core.exceptions import ValidationException
from app.models.account import AccountType
from app.models.scheduled_action import ScheduleType, ScheduledAction
from app.schemas.action import ActionCreateRequest, ActionDefinition, EntryDefinition
from app.schemas.scheduler import ScheduledActionCreateRequest, ScheduledActionUpdateRequest
from app.services.action_service import create_action
from app.services.execution_engine import execute_action
from app.services.scheduler_service import (
    activate_schedule,
    create_scheduled_action,
    deactivate_schedule,
    delete_scheduled_action,
    is_due,
    list_scheduled_actions,
    parse_interval,
    update_scheduled_action,
    validate_cron,
)
from tests.factories.account_factory import AccountFactory
from tests.factories.scheduled_action_factory import ScheduledActionFactory


class TestCronValidation:
    def test_valid_cron(self):
        assert validate_cron("0 9 * * 1") is True
        assert validate_cron("*/5 * * * *") is True

    def test_invalid_cron(self):
        assert validate_cron("bad") is False
        assert validate_cron("") is False


class TestParseInterval:
    def test_minutes(self):
        assert parse_interval("30m") == 1800

    def test_hours(self):
        assert parse_interval("2h") == 7200

    def test_days(self):
        assert parse_interval("7d") == 604800

    def test_seconds(self):
        assert parse_interval("45s") == 45

    def test_invalid(self):
        with pytest.raises(ValueError):
            parse_interval("abc")


class TestCreateScheduledAction:
    def test_cron_schedule(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="ScheduleTest", definition=defn), user_id)

        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="cron",
            schedule_value="0 9 * * 1",
        )
        schedule = create_scheduled_action(db_session, req, user_id)
        assert schedule.schedule_type == ScheduleType.CRON
        assert schedule.schedule_value == "0 9 * * 1"
        assert schedule.is_active is True

    def test_invalid_cron_expression(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="BadCron", definition=defn), user_id)

        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="cron",
            schedule_value="bad crontab",
        )
        with pytest.raises(ValidationException):
            create_scheduled_action(db_session, req, user_id)

    def test_interval_schedule(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="IntervalTest", definition=defn), user_id)

        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="interval",
            schedule_value="1h",
        )
        schedule = create_scheduled_action(db_session, req, user_id)
        assert schedule.schedule_type == ScheduleType.INTERVAL

    def test_one_time_success_with_dates(self, db_session):
        from datetime import datetime, timezone
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="OneTimeOK", definition=defn), user_id)

        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="one_time",
            schedule_value="once",
            start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
            end_date=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        schedule = create_scheduled_action(db_session, req, user_id)
        assert schedule.schedule_type == ScheduleType.ONE_TIME
        assert schedule.start_date is not None
        assert schedule.end_date is not None

    def test_one_time_requires_dates(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="OneTimeTest", definition=defn), user_id)

        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="one_time",
            schedule_value="once",
        )
        with pytest.raises(ValidationException):
            create_scheduled_action(db_session, req, user_id)


class TestIsDue:
    def test_never_executed(self, db_session):
        schedule = ScheduledActionFactory.build(
            schedule_type=ScheduleType.CRON,
            schedule_value="0 9 * * 1",
        )
        assert is_due(db_session, schedule, None) is True

    def test_recently_executed(self, db_session):
        from datetime import timedelta
        schedule = ScheduledActionFactory.build(
            schedule_type=ScheduleType.CRON,
            schedule_value="0 9 * * 1",
        )
        # Last success was 1 minute ago, cron is due next Monday
        last = datetime.now(timezone.utc) - timedelta(minutes=1)
        assert is_due(db_session, schedule, last) is False


class TestLifecycle:
    def test_activate_deactivate(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="Lifecycle", definition=defn), user_id)
        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="cron",
            schedule_value="0 9 * * 1",
        )
        schedule = create_scheduled_action(db_session, req, user_id)

        deactivated = deactivate_schedule(db_session, schedule.id)
        assert deactivated.is_active is False

        activated = activate_schedule(db_session, schedule.id)
        assert activated.is_active is True

    def test_delete(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="Deletable", definition=defn), user_id)
        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="cron",
            schedule_value="0 9 * * 1",
        )
        schedule = create_scheduled_action(db_session, req, user_id)

        delete_scheduled_action(db_session, schedule.id)
        assert db_session.get(ScheduledAction, schedule.id) is None

    def test_update(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="Updatable", definition=defn), user_id)
        req = ScheduledActionCreateRequest(
            action_id=action.id,
            schedule_type="cron",
            schedule_value="0 9 * * 1",
        )
        schedule = create_scheduled_action(db_session, req, user_id)

        update_req = ScheduledActionUpdateRequest(schedule_value="0 10 * * 1")
        updated = update_scheduled_action(db_session, schedule.id, update_req)
        assert updated.schedule_value == "0 10 * * 1"

    def test_list_excludes_inactive_by_default(self, db_session):
        user_id = __import__("uuid").uuid4()
        AccountFactory.create(db_session, name="Cash", type=AccountType.ASSET)
        AccountFactory.create(db_session, name="Revenue", type=AccountType.INCOME)
        defn = ActionDefinition(
            entries=[
                EntryDefinition(type="DR", account_name="Cash", amount_expression="input.amount"),
                EntryDefinition(type="CR", account_name="Revenue", amount_expression="input.amount"),
            ]
        )
        action = create_action(db_session, ActionCreateRequest(name="ListTest", definition=defn), user_id)

        s1 = create_scheduled_action(db_session, ScheduledActionCreateRequest(action_id=action.id, schedule_type="cron", schedule_value="0 9 * * 1"), user_id)
        s2 = create_scheduled_action(db_session, ScheduledActionCreateRequest(action_id=action.id, schedule_type="cron", schedule_value="0 10 * * 1"), user_id)
        deactivate_schedule(db_session, s2.id)

        all_active = list_scheduled_actions(db_session)
        assert len(all_active) == 1
        assert all_active[0].id == s1.id

        with_inactive = list_scheduled_actions(db_session, include_inactive=True)
        assert len(with_inactive) == 2
