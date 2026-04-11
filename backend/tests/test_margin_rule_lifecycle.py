"""Tests for margin rule lifecycle, release, apply and P/L summary."""
import pytest
from uuid import uuid4
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.models import (
    User,
    RoleEnum,
    Project,
    ProjectStatusEnum,
    Quotation,
    QuotationStatusEnum,
    QuotationLineItem,
    CostTypeEnum,
    MarginRuleStatusEnum,
)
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
        username="margin_admin",
        email="margin_admin@example.com",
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


def _create_quotation_with_item(db_session, user_id: int) -> Quotation:
    project = Project(
        name="PL Test Project",
        customer_name="PL Customer",
        status=ProjectStatusEnum.DRAFT,
        owner_id=user_id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    quotation = Quotation(
        project_id=project.id,
        created_by=user_id,
        currency="USD",
        status=QuotationStatusEnum.DRAFT,
        discount_percentage=0,
        margin_percentage=10,
        otc_amount=1000,
        mrc_amount=0,
        contract_duration_years=5,
        subtotal=0,
        total_price=0,
        gross_margin=0,
    )
    db_session.add(quotation)
    db_session.commit()
    db_session.refresh(quotation)

    line = QuotationLineItem(
        quotation_id=quotation.id,
        name="Server",
        quantity=1,
        unit_price=1000,
        line_total=1000,
        cost_type=CostTypeEnum.HARDWARE,
    )
    db_session.add(line)
    db_session.commit()
    db_session.refresh(quotation)
    return quotation


def _create_released_rule(client, auth_headers, name: str, priority: int = 50) -> int:
    create_response = client.post(
        "/api/v1/margin-rules/",
        headers=auth_headers,
        json={
            "rule_name": name,
            "priority": priority,
            "conditions": {"cost_type": "hardware"},
            "action": {"markup_percentage": 25},
        },
    )
    assert create_response.status_code == 201
    rule_id = create_response.json()["id"]

    submit_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/submit-review",
        headers=auth_headers,
    )
    assert submit_response.status_code == 200

    release_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/release",
        headers=auth_headers,
    )
    assert release_response.status_code == 200
    return rule_id


def _auth_headers_for_role(db_session, role: RoleEnum) -> dict:
    suffix = uuid4().hex[:8]
    user = User(
        username=f"{role.value}_{suffix}",
        email=f"{role.value}_{suffix}@example.com",
        hashed_password=get_password_hash("password"),
        role=role,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def test_margin_rule_lifecycle_and_apply(client, db_session, test_user, auth_headers):
    quotation = _create_quotation_with_item(db_session, test_user.id)

    create_response = client.post(
        "/api/v1/margin-rules/",
        headers=auth_headers,
        json={
            "rule_name": "Released 25% Rule",
            "priority": 100,
            "conditions": {"cost_type": "hardware"},
            "action": {"markup_percentage": 25},
        },
    )
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["status"] == MarginRuleStatusEnum.DRAFT.value

    submit_response = client.post(
        f"/api/v1/margin-rules/{created['id']}/submit-review",
        headers=auth_headers,
    )
    assert submit_response.status_code == 200
    assert submit_response.json()["status"] == MarginRuleStatusEnum.IN_REVIEW.value

    release_response = client.post(
        f"/api/v1/margin-rules/{created['id']}/release",
        headers=auth_headers,
    )
    assert release_response.status_code == 200
    assert release_response.json()["status"] == MarginRuleStatusEnum.RELEASED.value

    apply_response = client.post(
        f"/api/v1/margin-rules/{created['id']}/apply/projects/{quotation.project_id}/quotations/{quotation.id}",
        headers=auth_headers,
    )
    assert apply_response.status_code == 200
    applied = apply_response.json()
    assert applied["project_id"] == quotation.project_id
    assert float(applied["applied_margin_percentage"]) == 25.0
    assert float(applied["projected_profit"]) == 250.0

    db_session.refresh(quotation)
    assert float(quotation.margin_percentage) == 25.0
    assert float(quotation.price_before_discount) == 1000.0
    assert float(quotation.subtotal) == 1250.0
    assert float(quotation.total_price) == 1250.0

    quotation_response = client.get(f"/api/v1/quotations/{quotation.id}", headers=auth_headers)
    assert quotation_response.status_code == 200
    quotation_payload = quotation_response.json()
    assert quotation_payload["applied_margin_rule_id"] == created["id"]
    assert quotation_payload["applied_margin_rule_name"] == "Released 25% Rule"
    assert quotation_payload["applied_margin_rule_applied_at"] is not None

    pl_response = client.get("/api/v1/margin-rules/pl-summary", headers=auth_headers)
    assert pl_response.status_code == 200
    summary = pl_response.json()
    assert summary["application_count"] == 1
    assert summary["total_profit"] == 250.0


def test_margin_rule_binding_endpoints_list_and_delete(client, db_session, test_user, auth_headers):
    quotation = _create_quotation_with_item(db_session, test_user.id)
    rule_id = _create_released_rule(client, auth_headers, "Binding Flow Rule", priority=80)

    global_bind = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/global",
        headers=auth_headers,
        json={},
    )
    assert global_bind.status_code == 201
    global_binding = global_bind.json()
    assert global_binding["rule_id"] == rule_id
    assert global_binding["target_type"] == "global"
    assert global_binding["target_id"] is None

    project_bind = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/projects/{quotation.project_id}",
        headers=auth_headers,
        json={"priority_override": 120},
    )
    assert project_bind.status_code == 201
    project_binding = project_bind.json()
    assert project_binding["target_type"] == "project"
    assert project_binding["target_id"] == quotation.project_id
    assert project_binding["priority_override"] == 120

    quotation_bind = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/quotations/{quotation.id}",
        headers=auth_headers,
        json={},
    )
    assert quotation_bind.status_code == 201
    quotation_binding = quotation_bind.json()
    assert quotation_binding["target_type"] == "quotation"
    assert quotation_binding["target_id"] == quotation.id

    list_by_rule = client.get(f"/api/v1/margin-rules/bindings?rule_id={rule_id}", headers=auth_headers)
    assert list_by_rule.status_code == 200
    listed = list_by_rule.json()
    assert len(listed) == 3

    list_quotation_scope = client.get(
        f"/api/v1/margin-rules/bindings?rule_id={rule_id}&target_type=quotation&target_id={quotation.id}",
        headers=auth_headers,
    )
    assert list_quotation_scope.status_code == 200
    filtered = list_quotation_scope.json()
    assert len(filtered) == 1
    assert filtered[0]["id"] == quotation_binding["id"]

    delete_resp = client.delete(
        f"/api/v1/margin-rules/bindings/{project_binding['id']}",
        headers=auth_headers,
    )
    assert delete_resp.status_code == 204

    list_after_delete = client.get(f"/api/v1/margin-rules/bindings?rule_id={rule_id}", headers=auth_headers)
    assert list_after_delete.status_code == 200
    remaining = list_after_delete.json()
    remaining_ids = {item["id"] for item in remaining}
    assert project_binding["id"] not in remaining_ids
    assert len(remaining) == 2


def test_margin_rule_binding_requires_released_status(client, auth_headers):
    create_response = client.post(
        "/api/v1/margin-rules/",
        headers=auth_headers,
        json={
            "rule_name": "Draft Cannot Bind",
            "priority": 10,
            "conditions": {"cost_type": "hardware"},
            "action": {"markup_percentage": 10},
        },
    )
    assert create_response.status_code == 201
    rule_id = create_response.json()["id"]

    bind_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/global",
        headers=auth_headers,
        json={},
    )
    assert bind_response.status_code == 400
    assert "released" in bind_response.json()["detail"].lower()


def test_margin_rule_binding_forbidden_for_finance_write(client, db_session, auth_headers):
    rule_id = _create_released_rule(client, auth_headers, "Bind Forbidden Finance", priority=65)
    finance_headers = _auth_headers_for_role(db_session, RoleEnum.FINANCE)

    bind_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/global",
        headers=finance_headers,
        json={},
    )
    assert bind_response.status_code == 403
    assert "permissions" in bind_response.json()["detail"].lower()


def test_margin_rule_binding_delete_forbidden_for_sales(client, db_session, auth_headers, test_user):
    quotation = _create_quotation_with_item(db_session, test_user.id)
    rule_id = _create_released_rule(client, auth_headers, "Delete Forbidden Sales", priority=66)

    bind_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/quotations/{quotation.id}",
        headers=auth_headers,
        json={},
    )
    assert bind_response.status_code == 201
    binding_id = bind_response.json()["id"]

    sales_headers = _auth_headers_for_role(db_session, RoleEnum.SALES)
    delete_response = client.delete(
        f"/api/v1/margin-rules/bindings/{binding_id}",
        headers=sales_headers,
    )
    assert delete_response.status_code == 403
    assert "permissions" in delete_response.json()["detail"].lower()


def test_bind_quotation_immediately_sets_applied_rule_metadata(client, db_session, test_user, auth_headers):
    quotation = _create_quotation_with_item(db_session, test_user.id)
    rule_id = _create_released_rule(client, auth_headers, "Bind Immediate Apply Rule", priority=95)

    bind_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/quotations/{quotation.id}",
        headers=auth_headers,
        json={"is_enabled": True},
    )
    assert bind_response.status_code == 201

    db_session.refresh(quotation)
    assert float(quotation.margin_percentage) == 25.0
    assert float(quotation.price_before_discount) == 1000.0
    assert float(quotation.subtotal) == 1250.0
    assert float(quotation.total_price) == 1250.0

    quotation_response = client.get(f"/api/v1/quotations/{quotation.id}", headers=auth_headers)
    assert quotation_response.status_code == 200
    quotation_payload = quotation_response.json()
    assert quotation_payload["applied_margin_rule_id"] == rule_id
    assert quotation_payload["applied_margin_rule_name"] == "Bind Immediate Apply Rule"
    assert quotation_payload["applied_margin_rule_applied_at"] is not None


def test_bind_quotation_overrides_condition_matching(client, db_session, test_user, auth_headers):
    quotation = _create_quotation_with_item(db_session, test_user.id)

    create_response = client.post(
        "/api/v1/margin-rules/",
        headers=auth_headers,
        json={
            "rule_name": "Bind Ignore Conditions Rule",
            "priority": 96,
            "conditions": {"cost_type": "cloud"},
            "action": {"markup_percentage": 35},
        },
    )
    assert create_response.status_code == 201
    rule_id = create_response.json()["id"]

    assert client.post(f"/api/v1/margin-rules/{rule_id}/submit-review", headers=auth_headers).status_code == 200
    assert client.post(f"/api/v1/margin-rules/{rule_id}/release", headers=auth_headers).status_code == 200

    bind_response = client.post(
        f"/api/v1/margin-rules/{rule_id}/bindings/quotations/{quotation.id}",
        headers=auth_headers,
        json={"is_enabled": True},
    )
    assert bind_response.status_code == 201

    quotation_response = client.get(f"/api/v1/quotations/{quotation.id}", headers=auth_headers)
    assert quotation_response.status_code == 200
    quotation_payload = quotation_response.json()
    assert quotation_payload["applied_margin_rule_id"] == rule_id
    assert quotation_payload["applied_margin_rule_name"] == "Bind Ignore Conditions Rule"
