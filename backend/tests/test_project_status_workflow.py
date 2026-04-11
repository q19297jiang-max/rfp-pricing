"""Tests for project status workflow validation."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.models import Project, ProjectStatusEnum, RoleEnum, User
from app.core.security import create_access_token, get_password_hash

# setup in-memory db for testing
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
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db_session):
    user = User(
        username="statususer",
        email="status@example.com",
        hashed_password=get_password_hash("password"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(test_user):
    token = create_access_token(data={"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


def create_project(db_session, owner_id, status=ProjectStatusEnum.DRAFT):
    project = Project(
        name="Test project",
        customer_name="Test customer",
        status=status,
        owner_id=owner_id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


def test_valid_status_transition(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "under_review"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "under_review"


def test_invalid_status_transition(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "won"},
    )
    assert response.status_code == 400


def test_same_status_update(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.SUBMITTED)
    # updating to same status should be allowed
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "submitted"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "submitted"


def test_submitted_project_non_status_update_blocked(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.SUBMITTED)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"name": "Should be blocked"},
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Submitted projects cannot be modified except status"


def test_submitted_project_status_change_to_won_allowed(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.SUBMITTED)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "won"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "won"


def test_non_status_field_update(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"name": "New name"},
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New name"


def test_transition_from_under_review_to_won_blocked(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.UNDER_REVIEW)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "won"},
    )
    assert response.status_code == 400


def test_transition_from_draft_to_submitted_blocked(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "submitted"},
    )
    assert response.status_code == 400


def test_invalid_status_value_returns_400(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.SUBMITTED)
    response = client.put(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
        json={"status": "ProjectStatusEnum.NOT_A_REAL_STATUS"},
    )
    assert response.status_code == 400
    assert "Invalid project status" in response.json()["detail"]


def test_delete_draft_project_allowed(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.delete(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
    )
    assert response.status_code == 204


def test_delete_submitted_project_blocked(client, db_session, test_user, auth_headers):
    project = create_project(db_session, test_user.id, status=ProjectStatusEnum.SUBMITTED)
    response = client.delete(
        f"/api/v1/projects/{project.id}",
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Only draft projects can be deleted"


def test_sales_owner_can_delete_draft_project(client, db_session):
    sales_user = User(
        username="sales_delete_user",
        email="sales_delete@example.com",
        hashed_password=get_password_hash("password"),
        role=RoleEnum.SALES,
        is_active=True,
    )
    db_session.add(sales_user)
    db_session.commit()
    db_session.refresh(sales_user)

    token = create_access_token(data={"sub": str(sales_user.id)})
    sales_headers = {"Authorization": f"Bearer {token}"}

    project = create_project(db_session, sales_user.id, status=ProjectStatusEnum.DRAFT)
    response = client.delete(
        f"/api/v1/projects/{project.id}",
        headers=sales_headers,
    )
    assert response.status_code == 204


def test_sales_assignee_can_delete_draft_project(client, db_session, test_user):
    sales_user = User(
        username="sales_assignee_delete",
        email="sales_assignee_delete@example.com",
        hashed_password=get_password_hash("password"),
        role=RoleEnum.SALES,
        is_active=True,
    )
    db_session.add(sales_user)
    db_session.commit()
    db_session.refresh(sales_user)

    token = create_access_token(data={"sub": str(sales_user.id)})
    sales_headers = {"Authorization": f"Bearer {token}"}

    project = Project(
        name="Assigned draft project",
        customer_name="Assigned customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=test_user.id,
        assigned_to=sales_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    response = client.delete(
        f"/api/v1/projects/{project.id}",
        headers=sales_headers,
    )
    assert response.status_code == 204


def test_create_project_with_forecast_fields(client, auth_headers):
    payload = {
        "name": "Forecast Project",
        "customer_name": "Forecast Customer",
        "region": "SG",
        "opportunity_type": "RFP",
        "rfp_pricing_model": "managed_service",
        "card_volume_forecast_5y": 120000,
        "card_volume_forecast_10y": 260000,
        "transaction_volume_forecast_5y": 5000000,
        "transaction_volume_forecast_10y": 12000000,
    }

    response = client.post("/api/v1/projects", headers=auth_headers, json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["rfp_pricing_model"] == "managed_service"
    assert float(data["card_volume_forecast_5y"]) == 120000
    assert float(data["card_volume_forecast_10y"]) == 260000
    assert float(data["transaction_volume_forecast_5y"]) == 5000000
    assert float(data["transaction_volume_forecast_10y"]) == 12000000
