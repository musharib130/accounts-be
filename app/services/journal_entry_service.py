from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, select, desc

from app.core.exceptions import BadRequestException, NotFoundException, ValidationException
from app.models.account import Account
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine
from app.schemas.execution import JournalEntryCreateRequest
from app.services.period_service import assert_period_open


def create_manual_journal_entry(db: Session, request: JournalEntryCreateRequest, user_id: UUID) -> JournalEntry:
    dr_total = Decimal("0")
    cr_total = Decimal("0")
    account_map: dict[str, Account] = {}

    for line_item in request.lines:
        acct = account_map.get(line_item.account_name)
        if not acct:
            acct = db.exec(select(Account).where(Account.name == line_item.account_name)).first()
            if not acct:
                raise ValidationException(detail=f"Account '{line_item.account_name}' not found")
            if not acct.is_active:
                raise ValidationException(detail=f"Account '{line_item.account_name}' is not active")
            account_map[line_item.account_name] = acct

        if line_item.type == LineType.DR:
            dr_total += line_item.amount
        else:
            cr_total += line_item.amount

    if dr_total != cr_total:
        raise BadRequestException(detail=f"Imbalanced: DR={dr_total}, CR={cr_total}")

    entry_date = request.entry_date or datetime.now(timezone.utc)
    assert_period_open(db, entry_date)

    je = JournalEntry(
        description=request.description,
        reference=request.reference,
        entry_date=entry_date,
        created_by=user_id,
    )
    db.add(je)
    db.flush()

    for line_item in request.lines:
        acct = account_map[line_item.account_name]
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=acct.id,
            type=line_item.type,
            amount=line_item.amount,
        )
        db.add(txn)

    db.commit()
    db.refresh(je)
    return je


def get_journal_entry(db: Session, journal_entry_id: UUID) -> JournalEntry:
    je = db.get(JournalEntry, journal_entry_id)
    if not je:
        raise NotFoundException(detail="Journal entry not found")
    return je


def get_journal_entries(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    user_id: UUID | None = None,
) -> list[JournalEntry]:
    query = select(JournalEntry)
    if start_date:
        query = query.where(JournalEntry.entry_date >= start_date)
    if end_date:
        query = query.where(JournalEntry.entry_date <= end_date)
    if user_id:
        query = query.where(JournalEntry.created_by == user_id)
    query = query.order_by(desc(JournalEntry.created_at)).offset(skip).limit(limit)
    return db.exec(query).all()


def get_journal_entry_lines(db: Session, journal_entry_id: UUID) -> list[TransactionLine]:
    lines = db.exec(
        select(TransactionLine).where(TransactionLine.journal_entry_id == journal_entry_id)
    ).all()
    return lines


def reverse_journal_entry(
    db: Session,
    journal_entry_id: UUID,
    description: str | None,
    user_id: UUID,
) -> JournalEntry:
    original = db.get(JournalEntry, journal_entry_id)
    if not original:
        raise NotFoundException(detail="Journal entry not found")

    lines = db.exec(
        select(TransactionLine).where(TransactionLine.journal_entry_id == journal_entry_id)
    ).all()
    if not lines:
        raise BadRequestException(detail="Journal entry has no lines")

    rev_je = JournalEntry(
        description=description or f"Reversal of {original.description}",
        reference=f"REV-{original.id}",
        created_by=user_id,
    )
    db.add(rev_je)
    db.flush()

    for line in lines:
        rev_type = LineType.CR if line.type == LineType.DR else LineType.DR
        rev_line = TransactionLine(
            journal_entry_id=rev_je.id,
            account_id=line.account_id,
            type=rev_type,
            amount=line.amount,
        )
        db.add(rev_line)

    db.commit()
    db.refresh(rev_je)
    return rev_je
