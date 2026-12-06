from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.schemas.analytics import (
    AnalyticsOverviewOut,
    DiscrepancyBucket,
    MonthlyMetric,
)
from app.services.analytics_service import get_analytics_overview

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewOut)
def analytics_overview(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewOut:
    """Return organization-scoped financial intelligence KPIs and chart data."""
    return get_analytics_overview(
        db=db,
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
    )


@router.get("/reconciliation-trends", response_model=list[MonthlyMetric])
def reconciliation_trends(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MonthlyMetric]:
    """Return monthly financial processing trends scoped to the user's organization."""
    return get_analytics_overview(
        db=db,
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
    ).monthly_processing


@router.get("/discrepancy-distribution", response_model=list[DiscrepancyBucket])
def discrepancy_distribution(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DiscrepancyBucket]:
    """Return discrepancy category counts scoped to the user's organization."""
    return get_analytics_overview(
        db=db,
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
    ).discrepancy_distribution
