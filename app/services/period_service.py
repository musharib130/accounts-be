from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlmodel import Session, select, desc

from app.core.exceptions import BadRequestException, ConflictException, NotFoundException, ValidationException
from app.models.account import Account, AccountType
from app.models.fiscal_period import FiscalPeriod
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine
from app.schemas.reporting import FiscalPeriodCreateRequest
from app.services.reporting_service import income_statement


def create_period(db: Session, request: FiscalPeriodCreateRequest, user_id: UUID) -> FiscalPeriod:
    if request.end_date <= request.start_date:
        raise ValidationException(detail="end_date must be after start_date")

    existing = db.exec(
        select(FiscalPeriod).where(
            FiscalPeriod.start_date < request.end_date,
            FiscalPeriod.end_date > request.start_date,
        )
    ).first()
    if existing:
        raise ConflictException(detail="Period overlaps with an existing period")

    period = FiscalPeriod(
        name=request.name,
        start_date=request.start_date,
        end_date=request.end_date,
        created_by=user_id,
    )
    db.add(period)
    db.commit()
    db.refresh(period)
    return period


def list_periods(db: Session, skip: int = 0, limit: int = 100) -> list[FiscalPeriod]:
    query = select(FiscalPeriod).order_by(desc(FiscalPeriod.start_date)).offset(skip).limit(limit)
    return db.exec(query).all()


def close_period(db: Session, period_id: UUID, user_id: UUID) -> tuple[FiscalPeriod, JournalEntry]:
    period = db.get(FiscalPeriod, period_id)
    if not period:
        raise NotFoundException(detail="Period not found")
    if period.is_closed:
        raise BadRequestException(detail="Period is already closed")

    # Run income statement for the period
    stmt = income_statement(db, period.start_date, period.end_date)

    # Find or create Retained Earnings equity account
    retained = db.exec(
        select(Account).where(Account.name == "Retained Earnings")
    ).first()
    if not retained:
        retained = Account(name="Retained Earnings", type=AccountType.EQUITY)
        db.add(retained)
        db.flush()

    # Create closing journal entry
    now = datetime.now(timezone.utc)
    je = JournalEntry(
        description=f"Closing entry for period: {period.name}",
        reference=f"CLOSE-{period.id}",
        entry_date=period.end_date,
        created_by=user_id,
        created_at=now,
    )
    db.add(je)
    db.flush()

    # DR each income account to zero it (income has CR normal balance, so DR = total)
    for income_row in stmt.income_rows:
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=income_row.account_id,
            type=LineType.DR,
            amount=income_row.amount,
        )
        db.add(txn)

    # CR each expense account to zero it (expense has DR normal balance, so CR = total)
    for expense_row in stmt.expense_rows:
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=expense_row.account_id,
            type=LineType.CR,
            amount=expense_row.amount,
        )
        db.add(txn)

    # Transfer net income to Retained Earnings
    if stmt.net_income > 0:
        # Net income: CR Retained Earnings
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=retained.id,
            type=LineType.CR,
            amount=stmt.net_income,
        )
        db.add(txn)
    elif stmt.net_income < 0:
        # Net loss: DR Retained Earnings
        txn = TransactionLine(
            journal_entry_id=je.id,
            account_id=retained.id,
            type=LineType.DR,
            amount=abs(stmt.net_income),
        )
        db.add(txn)

    # Mark period as closed
    period.is_closed = True
    period.closed_at = now
    period.closed_by = user_id
    db.add(period)
    db.commit()
    db.refresh(period)
    db.refresh(je)
    return period, je


def reopen_period(db: Session, period_id: UUID, user_id: UUID) -> FiscalPeriod:
    period = db.get(FiscalPeriod, period_id)
    if not period:
        raise NotFoundException(detail="Period not found")
    if not period.is_closed:
        raise BadRequestException(detail="Period is not closed")

    period.is_closed = False
    period.closed_at = None
    period.closed_by = None
    db.add(period)
    db.commit()
    db.refresh(period)
    return period


def assert_period_open(db: Session, entry_date: datetime) -> None:
    period = db.exec(
        select(FiscalPeriod).where(
            FiscalPeriod.start_date <= entry_date,
            FiscalPeriod.end_date >= entry_date,
            FiscalPeriod.is_closed == True,
        )
    ).first()
    if period:
        raise BadRequestException(
            detail=f"Cannot create entries in closed period '{period.name}'"
        )
