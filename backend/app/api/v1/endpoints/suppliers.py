from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Supplier
from app.db.session import get_db
from app.schemas.supplier import SupplierOut

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])


@router.get("", response_model=list[SupplierOut])
def list_suppliers(db: Session = Depends(get_db)) -> list[SupplierOut]:
    """List registered MSME suppliers."""
    suppliers = db.scalars(select(Supplier).order_by(Supplier.name.asc())).all()
    return [SupplierOut.model_validate(s) for s in suppliers]
