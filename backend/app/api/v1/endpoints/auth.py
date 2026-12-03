from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.db.models import Organization, User
from app.db.session import get_db
from app.schemas.auth import (
    CreateOrgUserRequest,
    LoginRequest,
    OrganizationOut,
    RegisterRequest,
    TokenResponse,
    UserOut,
)
from app.services.audit_service import record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_organization_admin(
    payload: RegisterRequest, db: Session = Depends(get_db)
) -> TokenResponse:
    """Register a new MSME organization and its initial ADMIN user."""
    existing_user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if existing_user is not None:
        raise AppError("Email is already registered.", status_code=409, code="EMAIL_EXISTS")

    if payload.organization_gstin:
        existing_org = db.scalar(
            select(Organization).where(
                Organization.gstin == payload.organization_gstin.strip().upper()
            )
        )
        if existing_org is not None:
            raise AppError(
                "Organization GSTIN is already registered.",
                status_code=409,
                code="ORG_EXISTS",
            )

    org = Organization(
        name=payload.organization_name.strip(),
        gstin=payload.organization_gstin.strip().upper() if payload.organization_gstin else None,
        is_active=True,
    )
    db.add(org)
    db.flush()

    user = User(
        organization_id=org.id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="ADMIN",
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db=db,
        actor_id=user.id,
        actor_name=user.email,
        organization_id=org.id,
        action="USER_REGISTERED",
        entity_type="Organization",
        entity_id=str(org.id),
        details=f"Registered organization '{org.name}' with ADMIN '{user.email}'",
    )
    db.commit()
    db.refresh(user)
    db.refresh(org)

    token = create_access_token(user_id=user.id, organization_id=org.id, role=user.role)
    return TokenResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate with email and password and receive a Bearer JWT."""
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if (
        user is None
        or not user.is_active
        or not user.password_hash
        or not verify_password(payload.password, user.password_hash)
    ):
        raise AppError("Invalid email or password.", status_code=401, code="INVALID_CREDENTIALS")

    org = db.get(Organization, user.organization_id) if user.organization_id else None
    token = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        role=user.role,
    )
    return TokenResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org) if org else None,
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    """Return the authenticated user's profile (never includes password hash)."""
    return UserOut.model_validate(current_user)


@router.get("/users", response_model=list[UserOut])
def list_org_users(
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> list[UserOut]:
    """List users belonging to the authenticated ADMIN's organization."""
    users = db.scalars(
        select(User)
        .where(User.organization_id == current_user.organization_id)
        .order_by(User.created_at.desc())
    ).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_org_user(
    payload: CreateOrgUserRequest,
    current_user: User = Depends(require_roles("ADMIN")),
    db: Session = Depends(get_db),
) -> UserOut:
    """Create a user inside the authenticated ADMIN's organization."""
    existing = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if existing is not None:
        raise AppError("Email is already registered.", status_code=409, code="EMAIL_EXISTS")

    user = User(
        organization_id=current_user.organization_id,
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_log(
        db=db,
        actor_id=current_user.id,
        actor_name=current_user.email,
        organization_id=current_user.organization_id,
        action="ORG_USER_CREATED",
        entity_type="User",
        entity_id=str(user.id),
        details=f"Created {user.role} user '{user.email}'",
    )
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
