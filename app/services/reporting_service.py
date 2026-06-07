import csv
import io
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel
from sqlmodel import Session, select, func

from app.models.account import Account, AccountType
from app.models.journal_entry import JournalEntry
from app.models.transaction_line import LineType, TransactionLine
from app.schemas.reporting import (
    BalanceSheetResponse,
    BalanceSheetRow,
    CashFlowResponse,
    CashFlowRow,
    IncomeStatementResponse,
    IncomeStatementRow,
    TrialBalanceResponse,
    TrialBalanceRow,
)


def _get_account_balances(
    db: Session,
    start_date: datetime,
    end_date: datetime,
) -> list[dict]:
    """Return raw DR/CR sums per account in date range."""
    query = (
        select(
            TransactionLine.account_id,
            Account.name,
            Account.type,
            func.coalesce(
                func.sum(TransactionLine.amount).filter(TransactionLine.type == LineType.DR),
                Decimal("0"),
            ).label("total_dr"),
            func.coalesce(
                func.sum(TransactionLine.amount).filter(TransactionLine.type == LineType.CR),
                Decimal("0"),
            ).label("total_cr"),
        )
        .join(JournalEntry, TransactionLine.journal_entry_id == JournalEntry.id)
        .join(Account, TransactionLine.account_id == Account.id)
        .where(JournalEntry.entry_date >= start_date)
        .where(JournalEntry.entry_date <= end_date)
        .group_by(TransactionLine.account_id, Account.name, Account.type)
    )
    rows = db.exec(query).all()
    result = []
    for row in rows:
        result.append({
            "account_id": row.account_id,
            "account_name": row.name,
            "account_type": row.type,
            "total_dr": row.total_dr,
            "total_cr": row.total_cr,
        })
    return result


def _normal_balance(acct_type: str, total_dr: Decimal, total_cr: Decimal) -> Decimal:
    if acct_type in (AccountType.ASSET.value, AccountType.EXPENSE.value):
        return total_dr - total_cr
    return total_cr - total_dr


def trial_balance(db: Session, start_date: datetime, end_date: datetime) -> TrialBalanceResponse:
    balances = _get_account_balances(db, start_date, end_date)
    rows = []
    total_dr = Decimal("0")
    total_cr = Decimal("0")
    for b in balances:
        rows.append(TrialBalanceRow(
            account_id=b["account_id"],
            account_name=b["account_name"],
            account_type=b["account_type"],
            total_dr=b["total_dr"],
            total_cr=b["total_cr"],
            balance=_normal_balance(b["account_type"], b["total_dr"], b["total_cr"]),
        ))
        total_dr += b["total_dr"]
        total_cr += b["total_cr"]
    return TrialBalanceResponse(
        start_date=start_date,
        end_date=end_date,
        rows=rows,
        total_dr=total_dr,
        total_cr=total_cr,
    )


def income_statement(db: Session, start_date: datetime, end_date: datetime) -> IncomeStatementResponse:
    balances = _get_account_balances(db, start_date, end_date)
    income_rows = []
    expense_rows = []
    total_income = Decimal("0")
    total_expense = Decimal("0")
    for b in balances:
        if b["account_type"] == AccountType.INCOME.value:
            amt = _normal_balance(b["account_type"], b["total_dr"], b["total_cr"])
            income_rows.append(IncomeStatementRow(
                account_id=b["account_id"],
                account_name=b["account_name"],
                account_type=b["account_type"],
                amount=amt,
            ))
            total_income += amt
        elif b["account_type"] == AccountType.EXPENSE.value:
            amt = _normal_balance(b["account_type"], b["total_dr"], b["total_cr"])
            expense_rows.append(IncomeStatementRow(
                account_id=b["account_id"],
                account_name=b["account_name"],
                account_type=b["account_type"],
                amount=amt,
            ))
            total_expense += amt
    return IncomeStatementResponse(
        start_date=start_date,
        end_date=end_date,
        income_rows=income_rows,
        expense_rows=expense_rows,
        total_income=total_income,
        total_expense=total_expense,
        net_income=total_income - total_expense,
    )


def balance_sheet(db: Session, as_of_date: datetime) -> BalanceSheetResponse:
    balances = _get_account_balances(db, datetime(2000, 1, 1, tzinfo=timezone.utc), as_of_date)
    asset_rows = []
    liability_rows = []
    equity_rows = []
    total_assets = Decimal("0")
    total_liabilities = Decimal("0")
    total_equity = Decimal("0")
    for b in balances:
        amt = _normal_balance(b["account_type"], b["total_dr"], b["total_cr"])
        row = BalanceSheetRow(
            account_id=b["account_id"],
            account_name=b["account_name"],
            account_type=b["account_type"],
            amount=amt,
        )
        if b["account_type"] == AccountType.ASSET.value:
            asset_rows.append(row)
            total_assets += amt
        elif b["account_type"] == AccountType.LIABILITY.value:
            liability_rows.append(row)
            total_liabilities += amt
        elif b["account_type"] == AccountType.EQUITY.value:
            equity_rows.append(row)
            total_equity += amt
    return BalanceSheetResponse(
        as_of_date=as_of_date,
        asset_rows=asset_rows,
        liability_rows=liability_rows,
        equity_rows=equity_rows,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        total_equity=total_equity,
    )


def cashflow(db: Session, start_date: datetime, end_date: datetime) -> CashFlowResponse:
    cash_accounts = db.exec(
        select(Account).where(
            Account.type == AccountType.ASSET,
            func.lower(Account.name).like("%cash%"),
        )
    ).all()
    cash_ids = [a.id for a in cash_accounts]
    if not cash_ids:
        return CashFlowResponse(
            start_date=start_date,
            end_date=end_date,
            rows=[],
            total_inflow=Decimal("0"),
            total_outflow=Decimal("0"),
            net_change=Decimal("0"),
        )

    query = (
        select(
            TransactionLine.journal_entry_id,
            JournalEntry.entry_date,
            JournalEntry.description,
            TransactionLine.amount,
            TransactionLine.type,
        )
        .join(JournalEntry, TransactionLine.journal_entry_id == JournalEntry.id)
        .where(TransactionLine.account_id.in_(cash_ids))
        .where(JournalEntry.entry_date >= start_date)
        .where(JournalEntry.entry_date <= end_date)
        .order_by(JournalEntry.entry_date)
    )
    raw = db.exec(query).all()
    rows = []
    total_inflow = Decimal("0")
    total_outflow = Decimal("0")
    for r in raw:
        inflow = Decimal("0")
        outflow = Decimal("0")
        if r.type == LineType.DR:
            inflow = r.amount
            total_inflow += inflow
        else:
            outflow = r.amount
            total_outflow += outflow
        rows.append(CashFlowRow(
            journal_entry_id=r.journal_entry_id,
            entry_date=r.entry_date,
            description=r.description,
            inflow=inflow,
            outflow=outflow,
        ))
    return CashFlowResponse(
        start_date=start_date,
        end_date=end_date,
        rows=rows,
        total_inflow=total_inflow,
        total_outflow=total_outflow,
        net_change=total_inflow - total_outflow,
    )





def to_csv(data: list[BaseModel], headers: list[str]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for item in data:
        writer.writerow([str(getattr(item, h, "")) for h in headers])
    return output.getvalue()
