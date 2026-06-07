from datetime import datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from sqlmodel import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.services import reporting_service

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/trial-balance")
def trial_balance_endpoint(
    start_date: datetime = Query(...),
    end_date: datetime = Query(...),
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = reporting_service.trial_balance(db, start_date, end_date)
    if format == "csv":
        headers = ["account_name", "account_type", "total_dr", "total_cr", "balance"]
        csv_str = reporting_service.to_csv(result.rows, headers)
        return PlainTextResponse(csv_str, media_type="text/csv")
    return result


@router.get("/income-statement")
def income_statement_endpoint(
    start_date: datetime = Query(...),
    end_date: datetime = Query(...),
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = reporting_service.income_statement(db, start_date, end_date)
    if format == "csv":
        headers = ["account_name", "account_type", "amount"]
        csv_str = reporting_service.to_csv(result.income_rows + result.expense_rows, headers)
        return PlainTextResponse(csv_str, media_type="text/csv")
    return result


@router.get("/balance-sheet")
def balance_sheet_endpoint(
    as_of_date: datetime = Query(...),
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = reporting_service.balance_sheet(db, as_of_date)
    if format == "csv":
        headers = ["account_name", "account_type", "amount"]
        csv_str = reporting_service.to_csv(result.asset_rows + result.liability_rows + result.equity_rows, headers)
        return PlainTextResponse(csv_str, media_type="text/csv")
    return result


@router.get("/cashflow")
def cashflow_endpoint(
    start_date: datetime = Query(...),
    end_date: datetime = Query(...),
    format: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = reporting_service.cashflow(db, start_date, end_date)
    if format == "csv":
        headers = ["entry_date", "description", "inflow", "outflow"]
        csv_str = reporting_service.to_csv(result.rows, headers)
        return PlainTextResponse(csv_str, media_type="text/csv")
    return result
