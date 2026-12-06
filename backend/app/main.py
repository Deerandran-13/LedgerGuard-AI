from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import get_logger, setup_logging
from app.services.whatsapp_service import get_whatsapp_status

logger = get_logger(__name__)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.LOG_LEVEL)

    is_prod_strict = settings.ENVIRONMENT.strip().lower() == "production" and not settings.DEBUG
    application = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        openapi_url=None if is_prod_strict else f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=None if is_prod_strict else f"{settings.API_V1_PREFIX}/docs",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.API_V1_PREFIX)

    wa_status = get_whatsapp_status()
    if wa_status.configured:
        logger.info(
            "WhatsApp Cloud API configured (mode=%s, api_version=%s)",
            wa_status.mode,
            wa_status.api_version,
        )
    else:
        logger.warning(
            "WhatsApp Cloud API in %s mode; missing env vars: %s",
            wa_status.mode,
            ", ".join(wa_status.missing_env_vars),
        )
    return application


app = create_app()
