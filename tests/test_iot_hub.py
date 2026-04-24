"""
Tests for IoT Hub service.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.iot_hub.database import Base, get_db
from src.iot_hub.main import app
from src.iot_hub import seed_data

TEST_DATABASE_URL = "sqlite:///./test_iot_hub.db"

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
    assert resp.json()["service"] == "iot_hub"


# ─── Auth ─────────────────────────────────────────────────────────────────────

def test_login_success(client):
    resp = client.post("/auth/token", data={"username": "admin", "password": "admin"})
    assert resp.status_code == 200
    assert "access_token" in resp.json()


def test_login_wrong_password(client):
    resp = client.post("/auth/token", data={"username": "admin", "password": "wrong"})
    assert resp.status_code == 401


# ─── Products ─────────────────────────────────────────────────────────────────

def test_list_products(client, admin_token):
    resp = client.get("/products", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    products = resp.json()
    assert len(products) >= 1
    names = [p["name"] for p in products]
    assert "digital_frame_v1" in names


def test_get_digital_frame_product(client, admin_token):
    # List first to get ID
    resp = client.get("/products", headers=auth_headers(admin_token))
    products = resp.json()
    digital_frame = next(p for p in products if p["name"] == "digital_frame_v1")

    resp = client.get(f"/products/{digital_frame['id']}", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "digital_frame_v1"
    api_names = [a["name"] for a in data["apis"]]
    assert "show_image" in api_names
    assert "play_video" in api_names
    assert "show_series_of_images" in api_names
    assert "set_brightness" in api_names
    assert "search_content" in api_names
    assert "on_status_change" in api_names


def test_create_and_delete_product(client, admin_token):
    resp = client.post(
        "/products",
        json={"name": "test_product", "description": "Test", "tags": ["test"]},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 201
    pid = resp.json()["id"]

    resp = client.delete(f"/products/{pid}", headers=auth_headers(admin_token))
    assert resp.status_code == 204


def test_products_require_auth(client):
    resp = client.get("/products")
    assert resp.status_code == 401


# ─── Devices ──────────────────────────────────────────────────────────────────

def test_register_device(client, admin_token):
    # Get product id
    resp = client.get("/products", headers=auth_headers(admin_token))
    digital_frame = next(p for p in resp.json() if p["name"] == "digital_frame_v1")
    pid = digital_frame["id"]

    resp = client.post(
        "/devices/register",
        json={"device_id": "test-device-001", "product_id": pid, "name": "Test Frame"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["device_id"] == "test-device-001"
    assert "mqtt_broker" in data
    assert "topic_rpc_down" in data


def test_list_devices(client, admin_token):
    resp = client.get("/devices", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_get_device(client, admin_token):
    resp = client.get("/devices/test-device-001", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert resp.json()["device_id"] == "test-device-001"
    assert resp.json()["is_online"] is True


def test_device_usage_log(client, admin_token):
    resp = client.get("/devices/test-device-001/usage", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_device_events(client, admin_token):
    resp = client.get("/devices/test-device-001/events", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


# ─── Users ────────────────────────────────────────────────────────────────────

def test_create_user(client, admin_token):
    resp = client.post(
        "/users",
        json={
            "username": "testuser",
            "password": "testpass",
            "is_superadmin": False,
            "allowed_tags": ["area:china"],
            "is_active": True,
        },
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["username"] == "testuser"
    assert data["allowed_tags"] == ["area:china"]


def test_list_users(client, admin_token):
    resp = client.get("/users", headers=auth_headers(admin_token))
    assert resp.status_code == 200
    usernames = [u["username"] for u in resp.json()]
    assert "admin" in usernames
    assert "testuser" in usernames


def test_update_user(client, admin_token):
    resp = client.put(
        "/users/testuser",
        json={"allowed_tags": ["area:china", "release:v1"]},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200
    assert set(resp.json()["allowed_tags"]) == {"area:china", "release:v1"}


def test_delete_user(client, admin_token):
    resp = client.delete("/users/testuser", headers=auth_headers(admin_token))
    assert resp.status_code == 204


# ─── External API ─────────────────────────────────────────────────────────────

def test_external_list_products(client):
    resp = client.get("/external/products")
    assert resp.status_code == 200
    products = resp.json()
    assert any(p["name"] == "digital_frame_v1" for p in products)
    # Verify APIs are included
    digital_frame = next(p for p in products if p["name"] == "digital_frame_v1")
    api_names = [a["name"] for a in digital_frame["apis"]]
    assert "show_image" in api_names
