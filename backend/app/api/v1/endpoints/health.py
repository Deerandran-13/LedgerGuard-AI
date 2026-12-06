from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_db
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])
logger = get_logger(__name__)


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse | JSONResponse:
    """Verify API and database connectivity."""
    settings = get_settings()
    db_status = "connected"
    overall_status = "healthy"
    http_status = status.HTTP_200_OK

    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)
        db_status = "disconnected"
        overall_status = "unhealthy"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE

    payload = HealthResponse(
        status=overall_status,
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        database=db_status,
        sie_mode=settings.SIE_MODE,
        timestamp=datetime.now(timezone.utc),
    )

    if http_status != status.HTTP_200_OK:
        return JSONResponse(status_code=http_status, content=payload.model_dump(mode="json"))
    return payload


@router.get("/health/ready")
def readiness_check(db: Session = Depends(get_db)) -> JSONResponse:
    """Readiness probe verifying database connectivity and persistent upload directory."""
    settings = get_settings()
    try:
        db.execute(text("SELECT 1"))
        settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        logger.error("Readiness check failed: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"ready": False, "database": "unavailable"},
        )
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"ready": True, "database": "connected", "environment": settings.ENVIRONMENT},
    )
