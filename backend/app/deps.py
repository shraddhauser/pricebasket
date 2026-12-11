"""Shared FastAPI dependencies: current user, role checks and approved-vendor check."""

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import Forbidden, Unauthorized
from app.models import User, UserRole, Vendor, VendorStatus
from app.security import decode_access_token

# HTTPBearer adds the "Authorize" button to Swagger: paste the token from /api/auth/login.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise Unauthorized("Please log in to continue", "NOT_AUTHENTICATED")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise Unauthorized("Your session has expired. Please log in again", "TOKEN_EXPIRED")
    except jwt.InvalidTokenError:
        raise Unauthorized("Invalid token", "INVALID_TOKEN")

    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise Unauthorized("Account not found or disabled", "INVALID_TOKEN")
    return user


def require_role(*roles: UserRole):
    """Dependency factory: require_role(UserRole.admin) lets only admins through."""

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise Forbidden("You do not have permission to do this", "FORBIDDEN_ROLE")
        return user

    return checker


def get_approved_vendor(user: User = Depends(require_role(UserRole.vendor))) -> Vendor:
    vendor = user.vendor
    if vendor is None:
        raise Forbidden("No store is linked to this account", "NO_VENDOR_PROFILE")
    if vendor.status == VendorStatus.pending:
        raise Forbidden("Your store is awaiting admin approval", "VENDOR_PENDING")
    if vendor.status == VendorStatus.rejected:
        raise Forbidden("Your store application was rejected", "VENDOR_REJECTED")
    return vendor


def get_vendor_any_status(user: User = Depends(require_role(UserRole.vendor))) -> Vendor:
    """For vendor screens that a pending vendor may still open (e.g. earnings summary)."""
    if user.vendor is None:
        raise Forbidden("No store is linked to this account", "NO_VENDOR_PROFILE")
    return user.vendor
