from fastapi import APIRouter

from app.api.v1.endpoints import (
    approvals,
    audit_logs,
    dashboard,
    documents,
    health,
    reconciliation,
    suppliers,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(dashboard.router)
api_router.include_router(documents.router)
api_router.include_router(suppliers.router)
api_router.include_router(reconciliation.router)
api_router.include_router(approvals.router)
api_router.include_router(audit_logs.router)
