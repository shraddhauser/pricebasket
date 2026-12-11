"""Test setup: an in-memory SQLite database, fresh for every test.

Environment variables are set BEFORE the app is imported, so tests never touch
backend/.env or a real database, and the scheduler does not start.
"""

import os

os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL="sqlite://",
    JWT_SECRET="test-only-secret-not-used-anywhere-else",
    ENABLE_SCHEDULER="false",
    ENABLE_LIVE_SCRAPING="false",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, UserRole, Vendor, VendorStatus  # noqa: E402
from app.rate_limit import reset_rate_limit  # noqa: E402
from app.security import hash_password  # noqa: E402

TEST_PASSWORD = "Passw0rd!test"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    reset_rate_limit()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_user(
    db,
    email: str,
    role: UserRole,
    store: str | None = None,
    status: VendorStatus = VendorStatus.approved,
    commission_rate="10.00",
) -> User:
    user = User(name=email.split("@")[0].title(), email=email, role=role, password_hash=hash_password(TEST_PASSWORD))
    if store:
        user.vendor = Vendor(store_name=store, phone="9000000000", status=status, commission_rate=commission_rate)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def login(client, email: str) -> dict:
    res = client.post("/api/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
