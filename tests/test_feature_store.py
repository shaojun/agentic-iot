"""
Tests for Feature Store service.
"""

import os
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Enable debug mode (no external auth) for tests
os.environ["DISABLE_EXTERNAL_AUTH"] = "true"

from src.feature_store.database import Base, get_db
from src.feature_store.main import app
from src.feature_store import seed_data

TEST_DATABASE_URL = "sqlite:///./test_feature_store.db"

engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True, scope="module")
def setup_db():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    seed_data.run_all(db)
    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def admin_token(client):
    resp = client.post("/auth/token", data={"username": "admin", "password": "admin"})
    assert resp.status_code == 200
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ─── Health ───────────────────────────────────────────────────────────────────

def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["service"] == "feature_store"
    # external auth is disabled in tests
    assert data["external_auth_enabled"] is False


# ─── Auth ─────────────────────────────────────────────────────────────────────

def test_admin_login(client):
    resp = client.post("/auth/token", data={"username": "admin", "password": "admin"})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


def test_wrong_credentials(client):
    resp = client.post("/auth/token", data={"username": "admin", "password": "bad"})
    assert resp.status_code == 401


# ─── Developers ───────────────────────────────────────────────────────────────

def test_create_developer(client, admin_token):
    resp = client.post(
        "/developers",
        json={
            "username": "dev1",
            "password": "devpass",
            "assigned_product_ids": [1],
            "is_active": True,
        },
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 201
    assert resp.json()["username"] == "dev1"
    assert resp.json()["assigned_product_ids"] == [1]


def test_developer_login(client):
    resp = client.post("/auth/token", data={"username": "dev1", "password": "devpass"})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


def test_list_developers(client, admin_token):
    resp = client.get("/developers", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert any(d["username"] == "dev1" for d in resp.json())


# ─── Features CRUD ────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def sample_feature_id(client, admin_token):
    resp = client.post(
        "/features",
        json={
            "name": "show_image",
            "description": "Show an image on the digital frame",
            "product_id": 1,
            "feature_type": "raw_device_api",
            "device_api_name": "show_image",
            "tags": ["image"],
            "points_cost": "5.00",
            "is_published": True,
        },
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 201
    return resp.json()["id"]


def test_list_features(client, sample_feature_id):
    resp = client.get("/features")
    assert resp.status_code == 200
    assert any(f["id"] == sample_feature_id for f in resp.json())


def test_get_feature(client, sample_feature_id):
    resp = client.get(f"/features/{sample_feature_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "show_image"
    assert data["is_published"] is True


def test_list_published_only(client, sample_feature_id):
    resp = client.get("/features?published_only=true")
    assert resp.status_code == 200
    for f in resp.json():
        assert f["is_published"] is True


def test_update_feature(client, admin_token, sample_feature_id):
    resp = client.put(
        f"/features/{sample_feature_id}",
        json={"points_cost": "10.00"},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200
    assert float(resp.json()["points_cost"]) == 10.0


def test_developer_can_manage_assigned_product_feature(client):
    token = client.post("/auth/token", data={"username": "dev1", "password": "devpass"}).json()[
        "access_token"
    ]
    resp = client.post(
        "/features",
        json={
            "name": "dev_feature",
            "product_id": 1,
            "feature_type": "extended",
            "extended_url": "http://example.com/ext",
            "is_published": False,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 201


def test_developer_cannot_manage_unassigned_product(client):
    token = client.post("/auth/token", data={"username": "dev1", "password": "devpass"}).json()[
        "access_token"
    ]
    resp = client.post(
        "/features",
        json={
            "name": "unauthorized_feature",
            "product_id": 99,  # not assigned to dev1
            "feature_type": "raw_device_api",
            "device_api_name": "show_image",
            "is_published": False,
        },
        headers=auth_headers(token),
    )
    assert resp.status_code == 403


# ─── Billing ──────────────────────────────────────────────────────────────────

def test_topup_points(client, admin_token):
    resp = client.post(
        "/billing/topup",
        json={"username": "testcustomer", "amount": "100.00", "description": "Test top-up"},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["username"] == "testcustomer"
    assert float(data["balance"]) == 100.0


def test_get_balance(client, admin_token):
    resp = client.get("/billing/balance/testcustomer", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert float(resp.json()["balance"]) == 100.0


def test_list_transactions(client, admin_token):
    resp = client.get("/billing/transactions/testcustomer", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    txns = resp.json()
    assert len(txns) >= 1
    assert txns[0]["transaction_type"] == "purchase"


# ─── Feature call (debug mode – no external auth) ─────────────────────────────

def test_call_feature_insufficient_points(client, admin_token, sample_feature_id):
    """User with no balance cannot call a paid feature."""
    resp = client.post(
        f"/call/{sample_feature_id}",
        json={
            "username": "pooruser",
            "product_id": 1,
            "device_id": "dev-001",
            "params": {"image_url": "http://example.com/img.jpg"},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "insufficient_points"


def test_call_feature_with_enough_points(client, admin_token, sample_feature_id):
    """User with enough points gets the feature executed (IoT Hub call will fail in test, but points are deducted)."""
    # Top-up the user
    client.post(
        "/billing/topup",
        json={"username": "richuser", "amount": "50.00"},
        headers=auth_headers(admin_token),
    )

    resp = client.post(
        f"/call/{sample_feature_id}",
        json={
            "username": "richuser",
            "product_id": 1,
            "device_id": "dev-001",
            "params": {"image_url": "http://example.com/img.jpg"},
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    # Status may be "error" (IoT Hub not running in test), but points are deducted
    assert data["status"] in ("success", "error", "timeout")
    # Points should have been deducted (feature cost updated to 10)
    assert float(data["points_deducted"]) == 10.0
    assert float(data["remaining_balance"]) == 40.0


def test_call_nonexistent_feature(client):
    resp = client.post(
        "/call/99999",
        json={"username": "u", "product_id": 1, "device_id": "d"},
    )
    assert resp.status_code == 404


def test_call_feature_wrong_product(client, admin_token, sample_feature_id):
    """Feature is for product_id=1 but user claims product_id=2."""
    resp = client.post(
        f"/call/{sample_feature_id}",
        json={
            "username": "richuser",
            "product_id": 2,  # wrong product
            "device_id": "dev-001",
        },
    )
    assert resp.status_code == 403


# ─── Call logs ────────────────────────────────────────────────────────────────

def test_call_logs(client):
    resp = client.get("/call/logs/richuser")
    assert resp.status_code == 200
    logs = resp.json()
    assert len(logs) >= 1
