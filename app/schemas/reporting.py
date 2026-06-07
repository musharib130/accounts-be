from datetime import datetime
from decimal import Decimal
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class TrialBalanceRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    total_dr: Decimal
    total_cr: Decimal
    balance: Decimal


class TrialBalanceResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    rows: list[TrialBalanceRow]
    total_dr: Decimal
    total_cr: Decimal


class IncomeStatementRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    amount: Decimal


class IncomeStatementResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    income_rows: list[IncomeStatementRow]
    expense_rows: list[IncomeStatementRow]
    total_income: Decimal
    total_expense: Decimal
    net_income: Decimal


class BalanceSheetRow(BaseModel):
    account_id: UUID
    account_name: str
    account_type: str
    amount: Decimal


class BalanceSheetResponse(BaseModel):
    as_of_date: datetime
    asset_rows: list[BalanceSheetRow]
    liability_rows: list[BalanceSheetRow]
    equity_rows: list[BalanceSheetRow]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal


class CashFlowRow(BaseModel):
    journal_entry_id: UUID
    entry_date: datetime
    description: str
    inflow: Decimal
    outflow: Decimal


class CashFlowResponse(BaseModel):
    start_date: datetime
    end_date: datetime
    rows: list[CashFlowRow]
    total_inflow: Decimal
    total_outflow: Decimal
    net_change: Decimal


class FiscalPeriodCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    start_date: datetime
    end_date: datetime

    @model_validator(mode="after")
    def validate_date_order(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class FiscalPeriodResponse(BaseModel):
    id: UUID
    name: str
    start_date: datetime
    end_date: datetime
    is_closed: bool
    closed_at: Optional[datetime] = None
    closed_by: Optional[UUID] = None
    created_at: datetime
    created_by: UUID

    model_config = {"from_attributes": True}


class ClosePeriodResponse(BaseModel):
    period: FiscalPeriodResponse
    closing_entry_id: UUID
