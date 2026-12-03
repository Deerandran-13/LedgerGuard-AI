from collections.abc import Generator
from pathlib import Path
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.sie_client import get_sie_client
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.db.base import Base
from app.db.models import Organization, User
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def test_org_and_admin(db_session: Session) -> tuple[Organization, User]:
    org = Organization(name="Test MSME Org", gstin="27AABCT0000A1Z5", is_active=True)
    db_session.add(org)
    db_session.flush()
    admin = User(
        organization_id=org.id,
        email=f"admin_{uuid.uuid4().hex[:6]}@msme.in",
        full_name="Test Admin",
        password_hash=hash_password("AdminPass123!"),
        role="ADMIN",
        is_active=True,
    )
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(org)
    db_session.refresh(admin)
    return org, admin


@pytest.fixture()
def anon_client(db_session: Session, tmp_path: Path) -> Generator[TestClient, None, None]:
    settings = get_settings()
    original_upload_dir = settings.UPLOAD_DIR
    original_sie_mode = settings.SIE_MODE
    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.SIE_MODE = "mock"
    get_sie_client.cache_clear()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    settings.UPLOAD_DIR = original_upload_dir
    settings.SIE_MODE = original_sie_mode
    get_sie_client.cache_clear()


@pytest.fixture()
def client(
    anon_client: TestClient,
    test_org_and_admin: tuple[Organization, User],
) -> TestClient:
    org, admin = test_org_and_admin
    token = create_access_token(user_id=admin.id, organization_id=org.id, role=admin.role)
    anon_client.headers["Authorization"] = f"Bearer {token}"
    return anon_client
