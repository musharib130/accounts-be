import re
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, select

from app.core.exceptions import BadRequestException, ForbiddenException, NotFoundException, ValidationException
from app.models.account import Account
from app.models.action import Action
from app.models.action_log import ActionLog, LogStatus
from app.services.period_service import assert_period_open
from app.services.permission_service import check_permission
from app.models.action_version import ActionVersion
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine

AMOUNT_LITERAL = re.compile(r"^\d+(?:\.\d+)?$")
AMOUNT_INPUT = re.compile(r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)$")
AMOUNT_MULT = re.compile(r"^input\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\*\s*(\d+(?:\.\d+)?)$")


def resolve_amount(expression: str, input_data: dict[str, Decimal]) -> Decimal:
    m = AMOUNT_INPUT.match(expression)
    if m:
        field = m.group(1)
        if field not in input_data:
            raise BadRequestException(detail=f"Missing input field: '{field}'")
        return input_data[field]

    if AMOUNT_LITERAL.match(expression):
        return Decimal(expression)

    m = AMOUNT_MULT.match(expression)
    if m:
        field = m.group(1)
        if field not in input_data:
            raise BadRequestException(detail=f"Missing input field: '{field}'")
        return input_data[field] * Decimal(m.group(2))

    raise BadRequestException(detail=f"Invalid amount expression: '{expression}'")


def execute_action(
    db: Session,
    action_id: UUID,
    input_data: dict[str, Decimal],
    user_id: UUID,
    idempotency_key: str | None = None,
) -> JournalEntry:
    if idempotency_key:
        existing_log = db.exec(
            select(ActionLog).where(ActionLog.idempotency_key == idempotency_key)
        ).first()
        if existing_log:
            if existing_log.status == LogStatus.SUCCESS and existing_log.journal_entry_id:
                je = db.get(JournalEntry, existing_log.journal_entry_id)
                if je:
                    return je

    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if action.is_archived:
        raise BadRequestException(detail="Cannot execute archived action")
    if not check_permission(db, user_id, action_id):
        raise ForbiddenException(detail="No permission to execute this action")

    if not action.active_version_id:
        raise BadRequestException(detail="Action has no active version")

    version = db.get(ActionVersion, action.active_version_id)
    if not version:
        raise BadRequestException(detail="Active version not found")

    definition = version.definition_json
    entries = definition.get("entries", [])
    if len(entries) < 2:
        raise BadRequestException(detail="Definition must have at least 2 entries")

    resolved_entries: list[dict] = []
    dr_total = Decimal("0")
    cr_total = Decimal("0")
    account_map: dict[str, Account] = {}

    for entry in entries:
        account_name = entry.get("account_name")
        if account_name not in account_map:
            acct = db.exec(select(Account).where(Account.name == account_name)).first()
            if not acct:
                raise ValidationException(detail=f"Account '{account_name}' not found")
            if not acct.is_active:
                raise ValidationException(detail=f"Account '{account_name}' is not active")
            account_map[account_name] = acct

        amount = resolve_amount(entry["amount_expression"], input_data)
        entry_type = entry.get("type")

        if entry_type == "DR":
            dr_total += amount
        else:
            cr_total += amount

        resolved_entries.append({
            "type": entry_type,
            "account": account_map[account_name],
            "amount": amount,
        })

    if dr_total != cr_total:
        raise BadRequestException(
            detail=f"Imbalanced: DR={dr_total}, CR={cr_total}"
        )

    from datetime import datetime, timezone
    assert_period_open(db, datetime.now(timezone.utc))

    je = JournalEntry(
        description=f"Action: {action.name}",
        created_by=user_id,
    )
    db.add(je)
    db.flush()

    for re_entry in resolved_entries:
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=re_entry["account"].id,
            type=LineType(re_entry["type"]),
            amount=re_entry["amount"],
        )
        db.add(txn)

    log = ActionLog(
        action_id=action_id,
        action_version_id=version.id,
        journal_entry_id=je.id,
        triggered_by=user_id,
        idempotency_key=idempotency_key,
        status=LogStatus.SUCCESS,
    )
    db.add(log)

    db.commit()
    db.refresh(je)
    return je


def execute_dry_run(
    db: Session,
    action_id: UUID,
    input_data: dict[str, Decimal],
    user_id: UUID,
) -> JournalEntry:
    action = db.get(Action, action_id)
    if not action:
        raise NotFoundException(detail="Action not found")
    if action.is_archived:
        raise BadRequestException(detail="Cannot execute archived action")

    if not check_permission(db, user_id, action_id):
        raise ForbiddenException(detail="No permission to execute this action")

    version = db.get(ActionVersion, action.active_version_id)
    if not version:
        raise BadRequestException(detail="Active version not found")

    definition = version.definition_json
    entries = definition.get("entries", [])
    if len(entries) < 2:
        raise BadRequestException(detail="Definition must have at least 2 entries")

    resolved_entries: list[dict] = []
    dr_total = Decimal("0")
    cr_total = Decimal("0")
    account_map: dict[str, Account] = {}

    for entry in entries:
        account_name = entry.get("account_name")
        if account_name not in account_map:
            acct = db.exec(select(Account).where(Account.name == account_name)).first()
            if not acct:
                raise ValidationException(detail=f"Account '{account_name}' not found")
            if not acct.is_active:
                raise ValidationException(detail=f"Account '{account_name}' is not active")
            account_map[account_name] = acct

        amount = resolve_amount(entry["amount_expression"], input_data)
        entry_type = entry.get("type")

        if entry_type == "DR":
            dr_total += amount
        else:
            cr_total += amount

        resolved_entries.append({
            "type": entry_type,
            "account": account_map[account_name],
            "amount": amount,
        })

    if dr_total != cr_total:
        raise BadRequestException(
            detail=f"Imbalanced: DR={dr_total}, CR={cr_total}"
        )

    je = JournalEntry(
        description=f"Action: {action.name}",
        created_by=user_id,
    )
    return je
