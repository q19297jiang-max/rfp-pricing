"""Tests for financial metrics API."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from decimal import Decimal
from datetime import UTC, datetime, timedelta

from app.main import app
from app.core.database import Base, get_db
from app.models import User, Project, Quotation, QuotationLineItem, FinancialMetrics, ProjectStatusEnum, QuotationStatusEnum, RoleEnum
from app.core.security import create_access_token, get_password_hash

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
        username="testuser",
        email="test@example.com",
        hashed_password=get_password_hash("testpass"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def sales_user(db_session):
    user = User(
        username="salesuser",
        email="sales@example.com",
        hashed_password=get_password_hash("salespass"),
        role=RoleEnum.SALES,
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


@pytest.fixture
def sales_auth_headers(sales_user):
    token = create_access_token(data={"sub": str(sales_user.id)})
    return {"Authorization": f"Bearer {token}"}


def test_empty_database(client, auth_headers):
    """Test financial metrics with no data."""
    response = client.get("/api/v1/financial-metrics/", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total_revenue"] == 0.0
    assert data["total_cogs"] == 0.0
    assert data["total_gross_margin"] == 0.0
    assert data["gross_margin_percentage"] == 0.0
    assert data["average_quote_value"] == 0.0
    assert data["won_projects"] == 0
    assert data["lost_projects"] == 0
    assert data["win_rate"] == 0.0


def test_basic_revenue_aggregation(client, db_session, test_user, auth_headers):
    """Test that revenue is correctly summed from approved/sent quotations."""
    project = Project(
        name="Test project",
        customer_name="Test customer",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation1 = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("10000"),
        discount_percentage=Decimal("0"),
        margin_percentage=Decimal("20"),
        total_price=Decimal("10000"),
        currency="USD",
        status=QuotationStatusEnum.APPROVED,
        created_by=test_user.id,
    )
    quotation2 = Quotation(
        project_id=project.id,
        version_number=2,
        subtotal=Decimal("5000"),
        discount_percentage=Decimal("0"),
        margin_percentage=Decimal("20"),
        total_price=Decimal("5000"),
        currency="USD",
        status=QuotationStatusEnum.SENT,
        created_by=test_user.id,
    )
    db_session.add_all([quotation1, quotation2])
    db_session.commit()

    response = client.get("/api/v1/financial-metrics/", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    # 10000 + 5000 = 15000 revenue
    assert data["total_revenue"] == 15000.0
    # average = 15000 / 2 = 7500
    assert data["average_quote_value"] == 7500.0
    assert data["won_projects"] == 1
    assert data["lost_projects"] == 0
    assert data["win_rate"] == 100.0


def test_draft_quotations_excluded_from_revenue(client, db_session, test_user, auth_headers):
    """Test that draft quotations don't count toward revenue."""
    project = Project(
        name="Test project",
        customer_name="Test customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("5000"),
        discount_percentage=Decimal("0"),
        margin_percentage=Decimal("20"),
        total_price=Decimal("5000"),
        currency="USD",
        status=QuotationStatusEnum.DRAFT,
        created_by=test_user.id,
    )
    db_session.add(quotation)
    db_session.commit()

    response = client.get("/api/v1/financial-metrics/", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    # draft quotations not counted in revenue
    assert data["total_revenue"] == 0.0
    # but pending revenue should include them
    assert data["pending_revenue"] == 5000.0


def test_sales_user_filtering(client, db_session, test_user, sales_user, sales_auth_headers):
    """Test that sales users only see their own projects."""
    # project owned by admin
    admin_project = Project(
        name="Admin project",
        customer_name="Admin customer",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    # project owned by sales user
    sales_project = Project(
        name="Sales project",
        customer_name="Sales customer",
        status=ProjectStatusEnum.WON,
        owner_id=sales_user.id,
    )
    db_session.add_all([admin_project, sales_project])
    db_session.commit()
    db_session.refresh(admin_project)
    db_session.refresh(sales_project)

    # add quotation to sales project only
    quotation = Quotation(
        project_id=sales_project.id,
        version_number=1,
        subtotal=Decimal("5000"),
        discount_percentage=Decimal("0"),
        margin_percentage=Decimal("20"),
        total_price=Decimal("5000"),
        currency="USD",
        status=QuotationStatusEnum.SENT,
        created_by=sales_user.id,
    )
    db_session.add(quotation)
    db_session.commit()

    response = client.get("/api/v1/financial-metrics/", headers=sales_auth_headers)
    assert response.status_code == 200
    data = response.json()
    # sales user should only see their own (5000)
    assert data["total_revenue"] == 5000.0
    assert data["won_projects"] == 1


def test_win_rate_calculation(client, db_session, test_user, auth_headers):
    """Test win/loss rate and project counts."""
    projects = []
    for i, status in enumerate(
        [ProjectStatusEnum.WON, ProjectStatusEnum.WON, ProjectStatusEnum.LOST, ProjectStatusEnum.DRAFT]
    ):
        p = Project(
            name=f"Project {i}",
            customer_name=f"Customer {i}",
            status=status,
            owner_id=test_user.id,
        )
        db_session.add(p)
        projects.append(p)
    db_session.commit()

    response = client.get("/api/v1/financial-metrics/", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    # 2 won, 1 lost, 1 draft = 2 / (2+1) = 66.67% win rate
    assert data["won_projects"] == 2
    assert data["lost_projects"] == 1
    assert data["win_rate"] == pytest.approx(66.67, abs=0.01)


def test_project_specific_filter(client, db_session, test_user, auth_headers):
    """Test filtering metrics to a specific project."""
    project1 = Project(
        name="Project 1",
        customer_name="Customer 1",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    project2 = Project(
        name="Project 2",
        customer_name="Customer 2",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    db_session.add_all([project1, project2])
    db_session.commit()
    db_session.refresh(project1)
    db_session.refresh(project2)

    for proj_id, amount in [(project1.id, 1000), (project2.id, 2000)]:
        quotation = Quotation(
            project_id=proj_id,
            version_number=1,
            subtotal=Decimal(amount),
            discount_percentage=Decimal("0"),
            margin_percentage=Decimal("20"),
            total_price=Decimal(amount),
            currency="USD",
            status=QuotationStatusEnum.SENT,
            created_by=test_user.id,
        )
        db_session.add(quotation)
    db_session.commit()

    # filter to project 1 only
    response = client.get(
        "/api/v1/financial-metrics/",
        headers=auth_headers,
        params={"project_id": project1.id},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total_revenue"] == 1000.0


def test_unauthorized_access(client):
    """Test that unauthorized users get 401."""
    response = client.get("/api/v1/financial-metrics/")
    assert response.status_code == 401


def test_date_filtering(client, db_session, test_user, auth_headers):
    """Test that date range filtering works."""
    old_project = Project(
        name="Old project",
        customer_name="Old customer",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
        created_at=datetime.now(UTC) - timedelta(days=100),
    )
    new_project = Project(
        name="New project",
        customer_name="New customer",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
        created_at=datetime.now(UTC),
    )
    db_session.add_all([old_project, new_project])
    db_session.commit()
    db_session.refresh(old_project)
    db_session.refresh(new_project)

    # add quotations
    for proj in [old_project, new_project]:
        quotation = Quotation(
            project_id=proj.id,
            version_number=1,
            subtotal=Decimal("5000"),
            discount_percentage=Decimal("0"),
            margin_percentage=Decimal("20"),
            total_price=Decimal("5000"),
            currency="USD",
            status=QuotationStatusEnum.SENT,
            created_by=test_user.id,
        )
        db_session.add(quotation)
    db_session.commit()

    # 30-day filter should only include new project
    response = client.get("/api/v1/financial-metrics/", headers=auth_headers, params={"days": 30})
    assert response.status_code == 200
    data = response.json()
    assert data["total_revenue"] == 5000.0
    assert data["won_projects"] == 1


def test_finance_intelligence_endpoints(client, db_session, test_user, auth_headers):
    """Test summary/trends/funnel/alerts endpoints for finance intelligence."""
    project = Project(
        name="Finance Intelligence Project",
        customer_name="Insight Corp",
        region="APAC",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("10000"),
        price_before_discount=Decimal("12000"),
        discount_percentage=Decimal("16.67"),
        margin_percentage=Decimal("20"),
        gross_margin=Decimal("6000"),
        total_price=Decimal("10000"),
        currency="USD",
        status=QuotationStatusEnum.SENT,
        created_by=test_user.id,
    )
    db_session.add(quotation)
    db_session.commit()

    summary_response = client.get("/api/v1/financial-metrics/summary", headers=auth_headers, params={"days": 90})
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert "kpis" in summary
    assert "scorecards" in summary
    assert "pl_bridge" in summary
    assert summary["kpis"]["net_revenue"] == 10000.0

    trends_response = client.get("/api/v1/financial-metrics/trends", headers=auth_headers, params={"days": 180})
    assert trends_response.status_code == 200
    trends = trends_response.json()
    assert "points" in trends
    assert len(trends["points"]) >= 1

    funnel_response = client.get("/api/v1/financial-metrics/funnel", headers=auth_headers, params={"days": 180})
    assert funnel_response.status_code == 200
    funnel = funnel_response.json()
    assert "stages" in funnel
    assert "conversion" in funnel

    alerts_response = client.get("/api/v1/financial-metrics/alerts", headers=auth_headers, params={"days": 90})
    assert alerts_response.status_code == 200
    alerts = alerts_response.json()
    assert "alerts" in alerts
    assert len(alerts["alerts"]) >= 1


def test_finance_intelligence_phase2_endpoints(client, db_session, test_user, auth_headers):
    """Test segments, forecast, and drilldown endpoints."""
    project = Project(
        name="Segmented Project",
        customer_name="Market Corp",
        region="EMEA",
        opportunity_type="RFP",
        status=ProjectStatusEnum.UNDER_REVIEW,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("8000"),
        price_before_discount=Decimal("10000"),
        discount_percentage=Decimal("20"),
        margin_percentage=Decimal("18"),
        gross_margin=Decimal("4800"),
        total_price=Decimal("8000"),
        currency="USD",
        status=QuotationStatusEnum.APPROVED,
        created_by=test_user.id,
    )
    db_session.add(quotation)
    db_session.commit()

    segments_response = client.get(
        "/api/v1/financial-metrics/segments",
        headers=auth_headers,
        params={"days": 180, "dimension": "region"},
    )
    assert segments_response.status_code == 200
    segments = segments_response.json()
    assert "items" in segments
    assert len(segments["items"]) >= 1

    forecast_response = client.get(
        "/api/v1/financial-metrics/forecast",
        headers=auth_headers,
        params={"days": 180},
    )
    assert forecast_response.status_code == 200
    forecast = forecast_response.json()
    assert "base" in forecast
    assert "upside" in forecast
    assert "downside" in forecast

    drilldown_response = client.get(
        "/api/v1/financial-metrics/drilldown",
        headers=auth_headers,
        params={"days": 180, "limit": 10},
    )
    assert drilldown_response.status_code == 200
    drilldown = drilldown_response.json()
    assert "rows" in drilldown
    assert len(drilldown["rows"]) >= 1


def test_finance_intelligence_auto_seed_when_empty(client, auth_headers):
    """Finance intelligence endpoints auto-seed demo data when no in-period data exists."""
    summary_response = client.get(
        "/api/v1/financial-metrics/summary",
        headers=auth_headers,
        params={"days": 90},
    )
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert summary["kpis"]["net_revenue"] > 0
    assert summary["kpis"]["gross_profit"] > 0

    funnel_response = client.get(
        "/api/v1/financial-metrics/funnel",
        headers=auth_headers,
        params={"days": 90},
    )
    assert funnel_response.status_code == 200
    funnel = funnel_response.json()
    stage_map = {stage["name"]: stage["count"] for stage in funnel["stages"]}
    assert stage_map["Projects Created"] >= 5
    assert stage_map["Projects Won"] >= 1


def test_finance_intelligence_export_endpoints(client, db_session, test_user, auth_headers):
    """Test drilldown CSV export and executive snapshot export endpoints."""
    project = Project(
        name="Executive Export Project",
        customer_name="Board Corp",
        region="APAC",
        opportunity_type="RFP",
        status=ProjectStatusEnum.WON,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        version_number=1,
        subtotal=Decimal("12000"),
        price_before_discount=Decimal("14000"),
        discount_percentage=Decimal("14.29"),
        margin_percentage=Decimal("22"),
        gross_margin=Decimal("7200"),
        total_price=Decimal("12000"),
        currency="USD",
        status=QuotationStatusEnum.SENT,
        created_by=test_user.id,
    )
    db_session.add(quotation)
    db_session.commit()

    csv_response = client.get(
        "/api/v1/financial-metrics/export/drilldown.csv",
        headers=auth_headers,
        params={"days": 180, "limit": 50},
    )
    assert csv_response.status_code == 200
    assert csv_response.headers["content-type"].startswith("text/csv")
    assert "attachment; filename=\"finance_drilldown_180d.csv\"" in csv_response.headers["content-disposition"]
    assert "quotation_id,project_id,project_name" in csv_response.text

    snapshot_response = client.get(
        "/api/v1/financial-metrics/export/executive-snapshot",
        headers=auth_headers,
        params={"days": 90},
    )
    assert snapshot_response.status_code == 200
    snapshot = snapshot_response.json()
    assert "generated_at" in snapshot
    assert "narrative" in snapshot
    assert "kpis" in snapshot
    assert "top_segments" in snapshot
    assert "key_alerts" in snapshot

    brief_response = client.get(
        "/api/v1/financial-metrics/export/executive-brief",
        headers=auth_headers,
        params={"days": 90},
    )
    assert brief_response.status_code == 200
    brief = brief_response.json()
    assert brief["format"] == "pdf-ready-brief"
    assert "headline" in brief
    assert "sections" in brief
    assert len(brief["sections"]) >= 1
    assert "appendix" in brief

    markdown_response = client.get(
        "/api/v1/financial-metrics/export/executive-brief.md",
        headers=auth_headers,
        params={"days": 90},
    )
    assert markdown_response.status_code == 200
    assert markdown_response.headers["content-type"].startswith("text/markdown")
    assert "attachment; filename=\"finance_executive_brief_90d.md\"" in markdown_response.headers["content-disposition"]
    assert "# Finance Executive Brief" in markdown_response.text
    assert "## Headline" in markdown_response.text
