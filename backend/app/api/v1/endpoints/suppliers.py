from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import get_current_user
from app.db.models import Supplier, User
from app.db.session import get_db
from app.schemas.analytics import SupplierDetailOut, SupplierIntelligenceOut
from app.schemas.supplier import SupplierOut
from app.services.analytics_service import get_supplier_detail, list_supplier_intelligence

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.get("", response_model=list[SupplierOut])
def list_suppliers(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SupplierOut]:
    """List registered MSME suppliers (requires authentication)."""
    suppliers = db.scalars(select(Supplier).order_by(Supplier.name.asc())).all()
    return [SupplierOut.model_validate(s) for s in suppliers]


@router.get("/intelligence", response_model=list[SupplierIntelligenceOut])
def supplier_intelligence_list(
    sort_by: Literal["value", "discrepancies", "pending", "recent"] = Query(default="value"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[SupplierIntelligenceOut]:
    """List supplier-level reconciliation and discrepancy intelligence scoped to organization."""
    return list_supplier_intelligence(
        db=db,
        organization_id=current_user.organization_id,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@router.get("/{supplier_key}/analytics", response_model=SupplierDetailOut)
def supplier_analytics_detail(
    supplier_key: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SupplierDetailOut:
    """Get detailed transaction history and mismatch trends for a supplier."""
    detail = get_supplier_detail(
        db=db,
        organization_id=current_user.organization_id,
        supplier_key=supplier_key,
    )
    if detail is None:
        raise AppError("Supplier analytics not found.", status_code=404, code="NOT_FOUND")
    return detail
