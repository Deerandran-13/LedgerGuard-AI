from datetime import datetime, timedelta, timezone
from uuid import UUID

import bcrypt
import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.models import User
from app.db.session import get_db

VALID_ROLES = ("ADMIN", "FINANCE_MANAGER", "ACCOUNTANT", "VIEWER")

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: UUID,
    organization_id: UUID | None,
    role: str,
) -> str:
    """Create a signed JWT access token."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "org_id": str(organization_id) if organization_id else None,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(
            "Access token has expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="TOKEN_EXPIRED",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppError(
            "Invalid authentication token.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve and validate the authenticated active user from Bearer JWT."""
    if credentials is None or not credentials.credentials:
        raise AppError(
            "Authentication required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
        )

    claims = decode_access_token(credentials.credentials)
    sub = claims.get("sub")
    if not sub:
        raise AppError(
            "Invalid token subject.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
        )

    try:
        user_uuid = UUID(str(sub))
    except ValueError as exc:
        raise AppError(
            "Invalid token subject.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
        ) from exc

    user = db.get(User, user_uuid)
    if user is None or not user.is_active:
        raise AppError(
            "Authenticated user not found or inactive.",
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="UNAUTHORIZED",
        )
    return user


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing RBAC role membership."""

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        normalized_role = current_user.role.upper()
        if normalized_role not in allowed_roles:
            raise AppError(
                f"Role '{current_user.role}' is not authorized for this action.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="FORBIDDEN",
            )
        return current_user

    return _checker
