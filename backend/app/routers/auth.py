"""Auth routes: customer signup, vendor signup, login and current user."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import Conflict, Unauthorized
from app.models import User, UserRole, Vendor, VendorStatus
from app.rate_limit import check_login_rate_limit
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut, VendorRegisterIn
from app.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _ensure_email_free(db: Session, email: str) -> None:
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("An account with this email already exists", "EMAIL_TAKEN")


@router.post("/register", response_model=UserOut, status_code=201)
def register_customer(body: RegisterIn, db: Session = Depends(get_db)):
    """Create a customer account."""
    _ensure_email_free(db, body.email)
    user = User(name=body.name, email=body.email, password_hash=hash_password(body.password), role=UserRole.customer)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/register-vendor", response_model=UserOut, status_code=201)
def register_vendor(body: VendorRegisterIn, db: Session = Depends(get_db)):
    """Create a vendor user + store profile with status 'pending' (admin must approve)."""
    _ensure_email_free(db, body.email)
    if db.scalar(select(Vendor.id).where(Vendor.store_name == body.store_name.strip())):
        raise Conflict("A store with this name already exists", "STORE_NAME_TAKEN")
    user = User(name=body.name, email=body.email, password_hash=hash_password(body.password), role=UserRole.vendor)
    user.vendor = Vendor(store_name=body.store_name.strip(), phone=body.phone, gstin=body.gstin,
                         status=VendorStatus.pending)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenOut, dependencies=[Depends(check_login_rate_limit)])
def login(body: LoginIn, db: Session = Depends(get_db)):
    """Return a JWT access token. Same message for wrong email and wrong password."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is None or not verify_password(body.password, user.password_hash):
        raise Unauthorized("Incorrect email or password", "INVALID_CREDENTIALS")
    if not user.is_active:
        raise Unauthorized("This account has been disabled", "ACCOUNT_DISABLED")
    return TokenOut(access_token=create_access_token(user.id, user.role.value), role=user.role)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    """The logged-in user, including vendor store status for vendors."""
    return user
