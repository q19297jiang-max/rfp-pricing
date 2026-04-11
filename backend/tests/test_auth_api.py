"""Tests for authentication API behavior."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


def test_register_and_login_with_username(client):
    register_payload = {
        "username": "demo_admin",
        "email": "demo_admin@example.com",
        "password": "AdminPass123",
        "role": "admin",
    }

    register_resp = client.post("/api/v1/auth/register", json=register_payload)
    assert register_resp.status_code == 201

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "demo_admin", "password": "AdminPass123"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["access_token"]
    assert body["user"]["username"] == "demo_admin"
    assert body["user"]["role"] == "admin"


def test_login_supports_email_and_case_insensitive_identifier(client):
    register_payload = {
        "username": "AdminDemo",
        "email": "AdminDemo@Example.com",
        "password": "AdminPass123",
        "role": "admin",
    }

    register_resp = client.post("/api/v1/auth/register", json=register_payload)
    assert register_resp.status_code == 201

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": "  admindemo@example.com  ", "password": "AdminPass123"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["access_token"]
    assert body["user"]["role"] == "admin"
    assert body["user"]["email"] == "admindemo@example.com"
