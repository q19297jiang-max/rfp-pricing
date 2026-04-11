"""Unit tests for the dashboard API endpoint."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from decimal import Decimal

from app.main import app
from app.core.database import Base, get_db
from app.models import User, Project, Quotation, ProjectStatusEnum, QuotationStatusEnum, RoleEnum
from app.core.security import create_access_token, get_password_hash


# Create test database engine (in-memory SQLite)
TEST_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session():
    """Create a test database session."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    """Create a test client with a test database session."""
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
    """Create a test user with admin role."""
    user = User(
        username="testuser",
        email="test@example.com",
        hashed_password=get_password_hash("testpassword"),
        role=RoleEnum.ADMIN,
        is_active=True
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def test_user_sales(db_session):
    """Create a test user with sales role."""
    user = User(
        username="salesuser",
        email="sales@example.com",
        hashed_password=get_password_hash("salespassword"),
        role=RoleEnum.SALES,
        is_active=True
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(test_user):
    """Create authentication headers for the test user."""
    token = create_access_token(data={"sub": str(test_user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def auth_headers_sales(test_user_sales):
    """Create authentication headers for the sales user."""
    token = create_access_token(data={"sub": str(test_user_sales.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_projects_with_stats(db_session, test_user):
    """Create sample projects with various statuses for dashboard stats testing.

    Creates:
    - 2 active projects (draft, under_review)
    - 1 won project
    - 1 lost project
    Total: 4 projects, 50% win rate (1 won / 2 completed)
    """
    projects = []

    # Active project 1: draft
    project1 = Project(
        name="Active Project 1",
        customer_name="Customer A",
        region="US",
        opportunity_type="New Business",
        status=ProjectStatusEnum.DRAFT,
        owner_id=test_user.id
    )
    projects.append(project1)

    # Active project 2: under_review
    project2 = Project(
        name="Active Project 2",
        customer_name="Customer B",
        region="EU",
        opportunity_type="Expansion",
        status=ProjectStatusEnum.UNDER_REVIEW,
        owner_id=test_user.id
    )
    projects.append(project2)

    # Won project
    project3 = Project(
        name="Won Project",
        customer_name="Customer C",
        region="ASIA",
        opportunity_type="Renewal",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id
    )
    projects.append(project3)

    # Lost project
    project4 = Project(
        name="Lost Project",
        customer_name="Customer D",
        region="US",
        opportunity_type="New Business",
        status=ProjectStatusEnum.LOST,
        owner_id=test_user.id
    )
    projects.append(project4)

    # Add all projects to the session
    for project in projects:
        db_session.add(project)
    db_session.commit()

    # Refresh all projects
    for project in projects:
        db_session.refresh(project)

    return projects


@pytest.fixture
def sample_quotations(db_session, test_user, sample_projects_with_stats):
    """Create sample quotations for dashboard stats testing.

    Creates:
    - 1 draft quotation (pending)
    - 1 approved quotation (pending and contributes to total value)
    - 1 sent quotation (contributes to total value)
    """
    quotations = []
    projects = sample_projects_with_stats

    # Draft quotation for active project 1
    quotation1 = Quotation(
        project_id=projects[0].id,  # draft project
        version_number=1,
        subtotal=Decimal("10000.00"),
        discount_percentage=Decimal("0.00"),
        margin_percentage=Decimal("20.00"),
        total_price=Decimal("10000.00"),
        currency="USD",
        status=QuotationStatusEnum.DRAFT,
        created_by=test_user.id
    )
    quotations.append(quotation1)

    # Approved quotation for active project 2
    quotation2 = Quotation(
        project_id=projects[1].id,  # under_review project
        version_number=1,
        subtotal=Decimal("25000.00"),
        discount_percentage=Decimal("5.00"),
        margin_percentage=Decimal("18.00"),
        total_price=Decimal("23750.00"),
        currency="USD",
        status=QuotationStatusEnum.APPROVED,
        created_by=test_user.id
    )
    quotations.append(quotation2)

    # Sent quotation for won project
    quotation3 = Quotation(
        project_id=projects[2].id,  # won project
        version_number=1,
        subtotal=Decimal("50000.00"),
        discount_percentage=Decimal("10.00"),
        margin_percentage=Decimal("25.00"),
        total_price=Decimal("45000.00"),
        currency="USD",
        status=QuotationStatusEnum.SENT,
        created_by=test_user.id
    )
    quotations.append(quotation3)

    # Add all quotations to the session
    for quotation in quotations:
        db_session.add(quotation)
    db_session.commit()

    # Refresh all quotations
    for quotation in quotations:
        db_session.refresh(quotation)

    return quotations


def test_get_dashboard_stats(client, db_session, sample_projects_with_stats, sample_quotations, auth_headers):
    """Test dashboard stats calculation with sample data.

    Expected stats with sample data:
    - active_projects: 2 (draft, under_review)
    - pending_quotations: 2 (draft, approved)
    - win_rate: 50.0 (1 won / 2 completed)
    - total_quotation_value: 68750.00 (23750.00 approved + 45000.00 sent)
    """
    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    # Verify active projects count
    assert data["active_projects"] == 2

    # Verify pending quotations count (draft + approved)
    assert data["pending_quotations"] == 2

    # Verify win rate (1 won / 2 completed = 50%)
    assert data["win_rate"] == 50.0

    # Verify total quotation value (approved + sent)
    assert data["total_quotation_value"] == 68750.00


def test_get_dashboard_stats_empty_db(client, db_session, test_user, auth_headers):
    """Test dashboard stats when database is empty.

    Expected stats:
    - active_projects: 0
    - pending_quotations: 0
    - win_rate: 0.0
    - total_quotation_value: 0.0
    """
    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    # All values should be zero when no data exists
    assert data["active_projects"] == 0
    assert data["pending_quotations"] == 0
    assert data["win_rate"] == 0.0
    assert data["total_quotation_value"] == 0.0


def test_get_dashboard_stats_unauthorized(client):
    """Test dashboard stats endpoint returns 401 without authentication."""
    response = client.get("/api/v1/dashboard/stats")

    assert response.status_code == 401


def test_get_dashboard_stats_sales_user_filtered(
    client,
    db_session,
    test_user_sales,
    auth_headers_sales
):
    """Test dashboard stats for sales user only sees their own projects."""
    # Create projects owned by admin user (not visible to sales user)
    admin_user = User(
        username="adminuser",
        email="admin@example.com",
        hashed_password=get_password_hash("adminpassword"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(admin_user)
    db_session.flush()

    admin_project = Project(
        name="Admin Project",
        customer_name="Admin Customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=admin_user.id
    )
    db_session.add(admin_project)

    # Create project owned by sales user (visible to them)
    sales_project = Project(
        name="Sales Project",
        customer_name="Sales Customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=test_user_sales.id
    )
    db_session.add(sales_project)
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=auth_headers_sales)

    assert response.status_code == 200
    data = response.json()

    # Sales user should only see their own project
    assert data["active_projects"] == 1


def test_get_dashboard_stats_with_submitted_project(
    client,
    db_session,
    test_user,
    auth_headers
):
    """Test that submitted projects are counted as active."""
    project = Project(
        name="Submitted Project",
        customer_name="Test Customer",
        status=ProjectStatusEnum.SUBMITTED,
        owner_id=test_user.id
    )
    db_session.add(project)
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    # Submitted projects should be counted as active
    assert data["active_projects"] == 1


def test_get_dashboard_stats_win_rate_no_completed_projects(
    client,
    db_session,
    test_user,
    auth_headers
):
    """Test win rate calculation when there are no completed projects."""
    # Create only active projects (no won/lost)
    project = Project(
        name="Active Project",
        customer_name="Test Customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=test_user.id
    )
    db_session.add(project)
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    # Win rate should be 0 when there are no completed projects
    assert data["win_rate"] == 0.0


def test_get_dashboard_stats_total_value_rounding(
    client,
    db_session,
    test_user,
    auth_headers
):
    """Test that total quotation value is properly rounded to 2 decimal places."""
    # Create project with quotation that has many decimal places
    project = Project(
        name="Test Project",
        customer_name="Test Customer",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("10000.555"),
        discount_percentage=Decimal("0"),
        margin_percentage=Decimal("20"),
        total_price=Decimal("10000.555"),  # Should round to 10000.56
        currency="USD",
        status=QuotationStatusEnum.APPROVED,
        created_by=test_user.id
    )
    db_session.add(quotation)
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=auth_headers)

    assert response.status_code == 200
    data = response.json()

    # Total value should be rounded to 2 decimal places
    assert data["total_quotation_value"] == 10000.56


def test_get_dashboard_stats_invalid_token(client):
    """Test dashboard stats endpoint with invalid token."""
    headers = {"Authorization": "Bearer invalid_token_12345"}
    response = client.get("/api/v1/dashboard/stats", headers=headers)

    assert response.status_code == 401


def test_get_dashboard_stats_user_not_found_returns_401(client, db_session, test_user):
    """Test dashboard stats returns 401 when token subject user no longer exists."""
    token = create_access_token(data={"sub": str(test_user.id)})
    headers = {"Authorization": f"Bearer {token}"}

    db_session.delete(test_user)
    db_session.commit()

    response = client.get("/api/v1/dashboard/stats", headers=headers)

    assert response.status_code == 401
