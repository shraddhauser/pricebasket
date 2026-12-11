"""Auth tests: register, login, wrong password, role checks, pending vendor, no hash leaks."""
from fastapi import Depends

from app.deps import get_approved_vendor, require_role
from app.main import app
from app.models import UserRole, VendorStatus
from tests.conftest import TEST_PASSWORD, login, make_user


# Small probe routes so role checks can be tested before the real admin/vendor routers exist.
@app.get("/api/_test/admin-only", include_in_schema=False)
def _admin_only(user=Depends(require_role(UserRole.admin))):
    return {"ok": True}


@app.get("/api/_test/vendor-only", include_in_schema=False)
def _vendor_only(vendor=Depends(get_approved_vendor)):
    return {"store": vendor.store_name}


def test_register_customer_and_login(client):
    res = client.post("/api/auth/register", json={"name": "Asha", "email": "Asha@Example.com", "password": TEST_PASSWORD})
    assert res.status_code == 201
    body = res.json()
    assert body["email"] == "asha@example.com" and body["role"] == "customer"
    assert "password" not in str(body) and "hash" not in str(body)

    res = client.post("/api/auth/login", json={"email": "asha@example.com", "password": TEST_PASSWORD})
    assert res.status_code == 200
    token = res.json()["access_token"]
    assert res.json()["role"] == "customer"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "asha@example.com"
    assert "password_hash" not in me.json()


def test_duplicate_email_is_409(client):
    payload = {"name": "Asha", "email": "asha@example.com", "password": TEST_PASSWORD}
    assert client.post("/api/auth/register", json=payload).status_code == 201
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 409 and res.json()["code"] == "EMAIL_TAKEN"


def test_validation_errors_have_consistent_shape(client):
    res = client.post("/api/auth/register", json={"name": "A", "email": "not-an-email", "password": "short"})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert "email" in body["detail"] and "password" in body["detail"]


def test_wrong_password_is_401(client, db):
    make_user(db, "cust@example.com", UserRole.customer)
    res = client.post("/api/auth/login", json={"email": "cust@example.com", "password": "wrong-password"})
    assert res.status_code == 401
    assert res.json() == {"detail": "Incorrect email or password", "code": "INVALID_CREDENTIALS"}


def test_me_requires_token(client):
    res = client.get("/api/auth/me")
    assert res.status_code == 401 and res.json()["code"] == "NOT_AUTHENTICATED"
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer tampered.token.value"})
    assert res.status_code == 401 and res.json()["code"] == "INVALID_TOKEN"


def test_customer_hitting_admin_route_is_403(client, db):
    make_user(db, "cust@example.com", UserRole.customer)
    make_user(db, "admin@example.com", UserRole.admin)
    assert client.get("/api/_test/admin-only", headers=login(client, "cust@example.com")).status_code == 403
    assert client.get("/api/_test/admin-only", headers=login(client, "admin@example.com")).status_code == 200


def test_vendor_registration_starts_pending_and_gets_403(client):
    res = client.post("/api/auth/register-vendor", json={
        "name": "Vikram", "email": "vik@example.com", "password": TEST_PASSWORD,
        "store_name": "Green Valley Organics", "phone": "9876543210",
    })
    assert res.status_code == 201
    assert res.json()["vendor"]["status"] == "pending"

    res = client.get("/api/_test/vendor-only", headers=login(client, "vik@example.com"))
    assert res.status_code == 403
    assert res.json() == {"detail": "Your store is awaiting admin approval", "code": "VENDOR_PENDING"}


def test_approved_vendor_passes_vendor_check(client, db):
    make_user(db, "shop@example.com", UserRole.vendor, store="Sharma Kirana Store", status=VendorStatus.approved)
    res = client.get("/api/_test/vendor-only", headers=login(client, "shop@example.com"))
    assert res.status_code == 200 and res.json()["store"] == "Sharma Kirana Store"


def test_login_rate_limit(client, db):
    make_user(db, "cust@example.com", UserRole.customer)
    for _ in range(5):
        client.post("/api/auth/login", json={"email": "cust@example.com", "password": "wrong-password"})
    res = client.post("/api/auth/login", json={"email": "cust@example.com", "password": TEST_PASSWORD})
    assert res.status_code == 429 and res.json()["code"] == "TOO_MANY_ATTEMPTS"
