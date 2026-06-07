from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from app.api.deps import get_current_user, get_db, require_admin
from app.models.user import User
from app.schemas.reporting import ClosePeriodResponse, FiscalPeriodCreateRequest, FiscalPeriodResponse
from app.services import period_service

router = APIRouter(prefix="/periods", tags=["periods"])


@router.get("", response_model=list[FiscalPeriodResponse])
def list_periods_endpoint(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return period_service.list_periods(db, skip=skip, limit=limit)


@router.post("", response_model=FiscalPeriodResponse, status_code=201)
def create_period_endpoint(
    body: FiscalPeriodCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return period_service.create_period(db, body, current_user.id)


@router.post("/{period_id}/close", response_model=ClosePeriodResponse)
def close_period_endpoint(
    period_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    period, je = period_service.close_period(db, period_id, current_user.id)
    return ClosePeriodResponse(
        period=FiscalPeriodResponse.model_validate(period, from_attributes=True),
        closing_entry_id=je.id,
    )


@router.post("/{period_id}/reopen", response_model=FiscalPeriodResponse)
def reopen_period_endpoint(
    period_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    period = period_service.reopen_period(db, period_id, current_user.id)
    return FiscalPeriodResponse.model_validate(period, from_attributes=True)
