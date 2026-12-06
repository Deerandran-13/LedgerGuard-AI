from fastapi import APIRouter

from app.api.v1.endpoints import (
    agent,
    analytics,
    approvals,
    audit_logs,
    auth,
    dashboard,
    documents,
    health,
    intelligence,
    reconciliation,
    suppliers,
    whatsapp,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(analytics.router)
api_router.include_router(intelligence.router)
api_router.include_router(dashboard.router)
api_router.include_router(documents.router)
api_router.include_router(suppliers.router)
api_router.include_router(reconciliation.router)
api_router.include_router(approvals.router)
api_router.include_router(audit_logs.router)
api_router.include_router(agent.router)
api_router.include_router(whatsapp.router)
