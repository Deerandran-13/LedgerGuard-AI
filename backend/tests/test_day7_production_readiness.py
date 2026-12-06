import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Organization
from scripts.seed_demo import DEMO_ORG_GSTIN, reset_demo_data, seed_demo_data


def test_production_config_rejects_insecure_defaults() -> None:
    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="dev-only-change-me-in-production-32bytes",
            CORS_ORIGINS=["https://app.ledgerguard.in"],
        )

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            DEBUG=True,
            JWT_SECRET_KEY="a-very-strong-production-secret-key-at-least-32-chars",
            CORS_ORIGINS=["https://app.ledgerguard.in"],
        )

    with pytest.raises(ValidationError):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            JWT_SECRET_KEY="a-very-strong-production-secret-key-at-least-32-chars",
            CORS_ORIGINS=["*"],
        )

    valid_prod = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        JWT_SECRET_KEY="a-very-strong-production-secret-key-at-least-32-chars",
        CORS_ORIGINS=["https://app.ledgerguard.in"],
    )
    assert valid_prod.ENVIRONMENT == "production"


def test_readiness_endpoint_reports_ready(anon_client: TestClient) -> None:
    resp = anon_client.get("/api/v1/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is True
    assert body["database"] == "connected"


def test_safe_demo_reset_only_affects_demo_org(
    db_session: Session,
    test_org_and_admin: tuple[Organization, object],
) -> None:
    real_org, _ = test_org_and_admin
    seed_demo_data(db_session)

    with pytest.raises(ValueError):
        reset_demo_data(db_session, confirm=False)

    res = reset_demo_data(db_session, confirm=True)
    assert res["removed_demo_orgs"] == 1
    assert res["created_reconciliations"] == 8

    # Real organization remains untouched
    assert db_session.get(Organization, real_org.id) is not None
    assert db_session.scalar(select(Organization).where(Organization.gstin == DEMO_ORG_GSTIN)) is not None
