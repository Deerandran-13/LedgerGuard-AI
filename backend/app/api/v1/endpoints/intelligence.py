from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.intelligence import (
    DuplicateFindingOut,
    FinancialExposureOut,
    PriorityItemOut,
)
from app.services.duplicate_detector import detect_duplicate_invoices
from app.services.exposure_service import compute_financial_exposure
from app.services.prioritization_service import compute_review_priorities
from app.services.report_service import generate_financial_report_csv

router = APIRouter(prefix="/intelligence", tags=["Financial Intelligence"])


def _validate_date_range(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise AppError(
            "start_date cannot be after end_date.",
            status_code=400,
            code="INVALID_DATE_RANGE",
        )


@router.get("/duplicates", response_model=list[DuplicateFindingOut])
def list_duplicate_invoices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DuplicateFindingOut]:
    """Detect evidence-based potential duplicate invoices within the user's organization."""
    return detect_duplicate_invoices(db=db, organization_id=current_user.organization_id)


@router.get("/exposure", response_model=FinancialExposureOut)
def get_financial_exposure(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FinancialExposureOut:
    """Compute non-double-counted financial exposure for the user's organization."""
    _validate_date_range(start_date, end_date)
    return compute_financial_exposure(
        db=db,
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/priorities", response_model=list[PriorityItemOut])
def list_review_priorities(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[PriorityItemOut]:
    """Return deterministic, explainable review priorities for organization reconciliations."""
    _validate_date_range(start_date, end_date)
    return compute_review_priorities(
        db=db,
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@router.get("/reports/export")
def export_financial_report(
    report_type: Literal[
        "reconciliation_summary",
        "discrepancy_report",
        "supplier_analysis",
        "financial_exposure",
        "duplicate_invoices",
        "approval_history",
    ] = Query(default="reconciliation_summary"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download an organization-scoped CSV financial intelligence report."""
    _validate_date_range(start_date, end_date)
    try:
        csv_text, filename = generate_financial_report_csv(
            db=db,
            organization_id=current_user.organization_id,
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
        )
    except ValueError as exc:
        raise AppError(str(exc), status_code=400, code="INVALID_REPORT_TYPE") from exc

    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
