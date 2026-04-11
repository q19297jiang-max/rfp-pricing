"""Tests for quotation lifecycle and versioning guards."""
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models import CostTypeEnum, PricingCategory, PricingItem, Project, ProjectStatusEnum, RoleEnum, User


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


@pytest.fixture
def test_user(db_session):
    user = User(
        username="quoteuser",
        email="quote@example.com",
        hashed_password=get_password_hash("testpass"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def _auth_headers(user_id: int):
    return {"Authorization": f"Bearer {create_access_token(data={'sub': str(user_id)})}"}


def _create_project(db_session, owner_id: int) -> Project:
    project = Project(
        name="Lifecycle Project",
        customer_name="Acme",
        region="SG",
        opportunity_type="RFP",
        card_volume_forecast_5y=100000,
        card_volume_forecast_10y=220000,
        transaction_volume_forecast_5y=5000000,
        transaction_volume_forecast_10y=11000000,
        owner_id=owner_id,
        deadline=datetime.now(UTC) + timedelta(days=30),
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


def _create_minimal_catalog(db_session):
    hardware_root = PricingCategory(name="Hardware", level=0)
    software_root = PricingCategory(name="Software", level=0)
    cloud_root = PricingCategory(name="Cloud", level=0)
    db_session.add_all([hardware_root, software_root, cloud_root])
    db_session.flush()

    hardware_leaf = PricingCategory(name="Servers", level=1, parent_id=hardware_root.id)
    software_leaf = PricingCategory(name="Licensing", level=1, parent_id=software_root.id)
    cloud_leaf = PricingCategory(name="Compute", level=1, parent_id=cloud_root.id)
    db_session.add_all([hardware_leaf, software_leaf, cloud_leaf])
    db_session.flush()

    db_session.add_all(
        [
            PricingItem(
                category_id=hardware_leaf.id,
                name="App Server",
                sku="HW-APP-SERVER",
                price=2000,
                currency="USD",
                cost_type=CostTypeEnum.HARDWARE,
                unit="each",
                is_active=True,
            ),
            PricingItem(
                category_id=hardware_leaf.id,
                name="Storage Array",
                sku="HW-STORAGE",
                price=5000,
                currency="USD",
                cost_type=CostTypeEnum.HARDWARE,
                unit="each",
                is_active=True,
            ),
            PricingItem(
                category_id=software_leaf.id,
                name="Platform License",
                sku="SW-PLATFORM",
                price=1200,
                currency="USD",
                cost_type=CostTypeEnum.SOFTWARE,
                unit="year",
                is_active=True,
            ),
            PricingItem(
                category_id=software_leaf.id,
                name="Professional Service Man Day",
                sku="SW-MANDAY",
                price=900,
                currency="USD",
                cost_type=CostTypeEnum.MAN_DAY,
                unit="day",
                is_active=True,
            ),
            PricingItem(
                category_id=cloud_leaf.id,
                name="Cloud Compute Instance",
                sku="CL-COMPUTE",
                price=0.5,
                currency="USD",
                cost_type=CostTypeEnum.CLOUD,
                unit="hour",
                is_active=True,
            ),
            PricingItem(
                category_id=cloud_leaf.id,
                name="Managed Database",
                sku="CL-DB",
                price=0.7,
                currency="USD",
                cost_type=CostTypeEnum.CLOUD,
                unit="hour",
                is_active=True,
            ),
        ]
    )
    db_session.commit()


def test_single_active_draft_per_project_and_new_version_after_release(client, db_session, test_user):
    project = _create_project(db_session, test_user.id)
    headers = _auth_headers(test_user.id)

    first_create = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": project.id, "currency": "USD"},
    )
    assert first_create.status_code == 201
    first_quote = first_create.json()
    assert first_quote["version_number"] == 1
    assert first_quote["status"] == "draft"

    second_create = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": project.id, "currency": "USD"},
    )
    assert second_create.status_code == 409
    assert "Draft quotation already exists" in second_create.json()["detail"]

    release_first = client.put(
        f"/api/v1/quotations/{first_quote['id']}",
        headers=headers,
        json={"status": "approved"},
    )
    assert release_first.status_code == 200
    assert release_first.json()["status"] == "approved"

    third_create = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": project.id, "currency": "USD"},
    )
    assert third_create.status_code == 201
    assert third_create.json()["version_number"] == 2
    assert third_create.json()["status"] == "draft"


def test_cannot_create_quotation_for_won_or_lost_project(client, db_session, test_user):
    project = _create_project(db_session, test_user.id)
    project.status = ProjectStatusEnum.WON
    db_session.commit()

    headers = _auth_headers(test_user.id)
    create_response = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": project.id, "currency": "USD"},
    )

    assert create_response.status_code == 409
    assert "won or lost" in create_response.json()["detail"].lower()


def test_released_quotation_is_locked_for_update_and_delete(client, db_session, test_user):
    project = _create_project(db_session, test_user.id)
    headers = _auth_headers(test_user.id)

    created = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": project.id, "currency": "USD"},
    )
    assert created.status_code == 201
    quotation_id = created.json()["id"]

    released = client.put(
        f"/api/v1/quotations/{quotation_id}",
        headers=headers,
        json={"status": "approved"},
    )
    assert released.status_code == 200

    update_after_release = client.put(
        f"/api/v1/quotations/{quotation_id}",
        headers=headers,
        json={"discount_percentage": 10},
    )
    assert update_after_release.status_code == 409
    assert "Only draft quotations can be modified or deleted" in update_after_release.json()["detail"]

    delete_after_release = client.delete(
        f"/api/v1/quotations/{quotation_id}",
        headers=headers,
    )
    assert delete_after_release.status_code == 409
    assert "Only draft quotations can be modified or deleted" in delete_after_release.json()["detail"]


def test_export_payload_includes_generated_and_final_price_labels(client, db_session, test_user):
    project = _create_project(db_session, test_user.id)
    headers = _auth_headers(test_user.id)

    created = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": project.id,
            "currency": "USD",
            "otc_amount": 1000,
            "mrc_amount": 200,
            "contract_duration_years": 5,
            "margin_percentage": 20,
            "discount_percentage": 10,
        },
    )
    assert created.status_code == 201
    quote = created.json()

    exported = client.get(f"/api/v1/quotations/{quote['id']}/export/pdf", headers=headers)
    assert exported.status_code == 200

    payload = exported.json()
    assert payload["quotation_id"] == quote["id"]
    assert payload["quotation_version"] == quote["version_number"]

    summary = payload["pricing_summary"]
    assert summary["labels"]["system_generated_price"] == "System Generated Price"
    assert summary["labels"]["discounted_final_price"] == "Discounted Final Price"
    assert summary["otc_amount"] == 1000.0
    assert summary["mrc_amount"] == 200.0
    assert summary["contract_duration_years"] == 5
    assert summary["system_generated_price"] == 13000.0
    assert summary["subtotal"] == 15600.0
    assert summary["discounted_final_price"] == 14040.0
    assert "resource_sizing_assumptions" in summary
    assert summary["resource_sizing_assumptions"]["source"] in {"default", "configured"}

    pdf_payload = payload["pdf_template_payload"]
    assert pdf_payload["metadata"]["quotation_id"] == quote["id"]
    assert pdf_payload["metadata"]["project_id"] == project.id
    assert pdf_payload["metadata"]["project_name"] == project.name
    assert pdf_payload["metadata"]["customer_name"] == project.customer_name
    assert pdf_payload["metadata"]["currency"] == "USD"
    assert pdf_payload["metadata"]["status"] == "draft"
    assert "generated_at" in pdf_payload["metadata"]

    pricing_overview = pdf_payload["sections"]["pricing_overview"]
    assert pricing_overview["system_generated_price"] == 13000.0
    assert pricing_overview["discounted_final_price"] == 14040.0
    assert "resource_sizing_assumptions" in pdf_payload["sections"]
    assert pdf_payload["sections"]["resource_sizing_assumptions"]["source"] in {"default", "configured"}
    assert isinstance(pdf_payload["sections"]["line_items"], list)


def test_create_quotation_prefills_from_historical_baseline(client, db_session, test_user):
    headers = _auth_headers(test_user.id)

    historical_project = Project(
        name="Historical Project",
        customer_name="Past Customer",
        region="SG",
        opportunity_type="RFP",
        rfp_pricing_model="managed_service",
        card_volume_forecast_5y=100000,
        card_volume_forecast_10y=220000,
        transaction_volume_forecast_5y=5000000,
        transaction_volume_forecast_10y=11000000,
        owner_id=test_user.id,
    )
    db_session.add(historical_project)
    db_session.commit()
    db_session.refresh(historical_project)

    historical_quote = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": historical_project.id,
            "currency": "USD",
            "otc_amount": 25000,
            "mrc_amount": 1500,
            "contract_duration_years": 5,
        },
    )
    assert historical_quote.status_code == 201

    historical_approved = client.put(
        f"/api/v1/quotations/{historical_quote.json()['id']}",
        headers=headers,
        json={"status": "approved"},
    )
    assert historical_approved.status_code == 200

    new_project = Project(
        name="New Forecast Project",
        customer_name="Future Customer",
        region="SG",
        opportunity_type="RFP",
        rfp_pricing_model="managed_service",
        card_volume_forecast_5y=110000,
        card_volume_forecast_10y=240000,
        transaction_volume_forecast_5y=5200000,
        transaction_volume_forecast_10y=11500000,
        owner_id=test_user.id,
    )
    db_session.add(new_project)
    db_session.commit()
    db_session.refresh(new_project)

    created = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": new_project.id,
            "currency": "USD",
            "discount_percentage": 0,
            "margin_percentage": 0,
        },
    )
    assert created.status_code == 201
    quote = created.json()
    assert quote["baseline_source"] == "forecast_factor_5y"
    assert quote["baseline_sample_size"] == 2
    assert float(quote["otc_amount"]) == pytest.approx(110000.0, rel=1e-6)
    assert float(quote["mrc_amount"]) == pytest.approx(round(5200000 / 5 / 12), rel=1e-6)


def test_create_quotation_uses_factor_based_baseline_with_auto_generated_line_items(client, db_session, test_user):
    _create_minimal_catalog(db_session)
    project = _create_project(db_session, test_user.id)
    headers = _auth_headers(test_user.id)

    created = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": project.id,
            "currency": "USD",
        },
    )
    assert created.status_code == 201
    quote = created.json()

    assert quote["baseline_source"] == "forecast_factor_5y"
    assert quote["baseline_sample_size"] == 2
    assert len(quote["line_items"]) > 0
    assert all((item.get("sku") or "").strip() for item in quote["line_items"])
    assert all(float(item.get("quantity") or 0) > 0 for item in quote["line_items"])
    assert all(
        str(item.get("category") or "").lower() in {"hardware", "software", "cloud", "man day"}
        for item in quote["line_items"]
    )

    line_item_total = sum(float(item.get("line_total") or 0) for item in quote["line_items"])
    assert line_item_total == pytest.approx(float(quote["price_before_discount"]), rel=1e-6)
    assert float(quote["otc_amount"]) > 0
    assert float(quote["mrc_amount"]) > 0


def test_create_quotation_strictly_maps_level0_types_and_formula_totals(client, db_session, test_user):
    _create_minimal_catalog(db_session)
    headers = _auth_headers(test_user.id)

    project = Project(
        name="Strict Mapping Project",
        customer_name="Acme",
        region="SG",
        opportunity_type="RFP",
        rfp_pricing_model="managed_service",
        card_volume_forecast_5y=1000000,
        card_volume_forecast_10y=2000000,
        transaction_volume_forecast_5y=10000000,
        transaction_volume_forecast_10y=20000000,
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    created = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": project.id,
            "currency": "USD",
        },
    )
    assert created.status_code == 201
    quote = created.json()

    assert float(quote["otc_amount"]) == pytest.approx(1000000.0, rel=1e-6)
    assert float(quote["mrc_amount"]) == pytest.approx(round(10000000 / 5 / 12), rel=1e-6)

    categories = {str(item.get("category") or "").lower() for item in quote["line_items"]}
    assert categories == {"hardware", "software", "cloud", "man day"}


def test_resource_sizing_assumptions_admin_can_update_and_affect_generated_price(client, db_session, test_user):
    _create_minimal_catalog(db_session)
    headers = _auth_headers(test_user.id)

    assumptions_response = client.get("/api/v1/resource-sizing/assumptions", headers=headers)
    assert assumptions_response.status_code == 200
    assert assumptions_response.json()["source"] in {"default", "configured"}

    baseline_project = Project(
        name="High Volume Baseline",
        customer_name="Acme",
        region="SG",
        opportunity_type="RFP",
        card_volume_forecast_5y=600000,
        card_volume_forecast_10y=1200000,
        transaction_volume_forecast_5y=60000000,
        transaction_volume_forecast_10y=120000000,
        owner_id=test_user.id,
    )
    db_session.add(baseline_project)
    db_session.commit()
    db_session.refresh(baseline_project)

    baseline_quote = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": baseline_project.id, "currency": "USD"},
    )
    assert baseline_quote.status_code == 201
    baseline_total = float(baseline_quote.json()["price_before_discount"])

    update_response = client.put(
        "/api/v1/resource-sizing/assumptions",
        headers=headers,
        json={
            "otc_per_card_factor": 1.5,
            "mrc_per_transaction_factor": 1.25,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["source"] == "configured"

    adjusted_project = Project(
        name="High Volume Adjusted",
        customer_name="Acme",
        region="SG",
        opportunity_type="RFP",
        card_volume_forecast_5y=600000,
        card_volume_forecast_10y=1200000,
        transaction_volume_forecast_5y=60000000,
        transaction_volume_forecast_10y=120000000,
        owner_id=test_user.id,
    )
    db_session.add(adjusted_project)
    db_session.commit()
    db_session.refresh(adjusted_project)

    adjusted_quote = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={"project_id": adjusted_project.id, "currency": "USD"},
    )
    assert adjusted_quote.status_code == 201
    adjusted_total = float(adjusted_quote.json()["price_before_discount"])

    assert adjusted_total > baseline_total
