"""Tests for pricing catalog import/export file endpoints."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.models import CostTypeEnum, PricingCategory, PricingItem, RoleEnum, User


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
        username="catalogadmin",
        email="catalog@example.com",
        hashed_password=get_password_hash("testpass"),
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


@pytest.fixture
def pricing_category(db_session):
    category = PricingCategory(name="Hardware", level=0)
    db_session.add(category)
    db_session.commit()
    db_session.refresh(category)
    return category


@pytest.fixture
def category_tree(db_session):
    root = PricingCategory(name="Infrastructure", level=0)
    db_session.add(root)
    db_session.commit()
    db_session.refresh(root)

    leaf = PricingCategory(name="Compute", parent_id=root.id, level=1)
    db_session.add(leaf)
    db_session.commit()
    db_session.refresh(leaf)

    return {"root": root, "leaf": leaf}


def test_import_pricing_items_csv(client, db_session, auth_headers, pricing_category):
    csv_content = (
        "category_id,name,sku,price,currency,cost_type\n"
        f"{pricing_category.id},Server A,HW-100,1200,USD,hardware\n"
        ",Missing Category,HW-101,1300,USD,hardware\n"
    )

    response = client.post(
        "/api/v1/catalog/items/import",
        headers=auth_headers,
        files={"file": ("catalog.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["created"] == 1
    assert payload["skipped"] == 1
    assert len(payload["errors"]) == 1

    items = db_session.query(PricingItem).all()
    assert len(items) == 1
    assert items[0].name == "Server A"
    assert float(items[0].price) == 1200.0


def test_export_pricing_items_xlsx(client, db_session, auth_headers, pricing_category):
    db_item = PricingItem(
        category_id=pricing_category.id,
        sku="HW-EX-1",
        name="Exported Server",
        price=2500,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(db_item)
    db_session.commit()

    response = client.get("/api/v1/catalog/export/items", headers=auth_headers)

    assert response.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" in response.headers["content-type"]
    assert "pricing-items.xlsx" in response.headers["content-disposition"]

    workbook = load_workbook(filename=BytesIO(response.content))
    sheet = workbook.active
    headers = [cell.value for cell in sheet[1]]
    first_data_row = [cell.value for cell in sheet[2]]

    assert headers[:5] == ["category_id", "sku", "name", "description", "vendor"]
    assert first_data_row[1] == "HW-EX-1"
    assert first_data_row[2] == "Exported Server"
    assert first_data_row[5] == 2500


def test_create_item_rejects_non_leaf_category(client, auth_headers, category_tree):
    response = client.post(
        "/api/v1/catalog/items",
        headers=auth_headers,
        json={
            "category_id": category_tree["root"].id,
            "name": "Top Level SKU",
            "price": 100,
            "currency": "USD",
            "cost_type": "hardware",
        },
    )

    assert response.status_code == 400
    assert "not a leaf category" in response.json()["detail"]


def test_update_item_rejects_non_leaf_category(client, db_session, auth_headers, category_tree):
    item = PricingItem(
        category_id=category_tree["leaf"].id,
        sku="HW-LEAF-1",
        name="Leaf SKU",
        price=200,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)

    response = client.put(
        f"/api/v1/catalog/items/{item.id}",
        headers=auth_headers,
        json={"category_id": category_tree["root"].id},
    )

    assert response.status_code == 400
    assert "not a leaf category" in response.json()["detail"]


def test_import_rejects_non_leaf_category(client, auth_headers, category_tree):
    csv_content = (
        "category_id,name,sku,price,currency,cost_type\n"
        f"{category_tree['root'].id},Parent SKU,HW-PARENT,900,USD,hardware\n"
    )

    response = client.post(
        "/api/v1/catalog/items/import",
        headers=auth_headers,
        files={"file": ("catalog.csv", csv_content, "text/csv")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["created"] == 0
    assert payload["skipped"] == 1
    assert "not a leaf category" in payload["errors"][0]["error"]


def test_delete_category_rejects_children_or_items(client, db_session, auth_headers, category_tree):
    response = client.delete(
        f"/api/v1/catalog/categories/{category_tree['root'].id}",
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "child categories" in response.json()["detail"]

    leaf_item = PricingItem(
        category_id=category_tree["leaf"].id,
        sku="HW-LEAF-DEL",
        name="Leaf Delete Guard",
        price=300,
        currency="USD",
        cost_type=CostTypeEnum.HARDWARE,
        unit="each",
        is_active=True,
    )
    db_session.add(leaf_item)
    db_session.commit()

    response = client.delete(
        f"/api/v1/catalog/categories/{category_tree['leaf'].id}",
        headers=auth_headers,
    )
    assert response.status_code == 400
    assert "SKU items" in response.json()["detail"]


def test_update_category_rejects_self_or_descendant_parent(client, db_session, auth_headers):
    root = PricingCategory(name="Root A", level=0)
    db_session.add(root)
    db_session.commit()
    db_session.refresh(root)

    child = PricingCategory(name="Child A", parent_id=root.id, level=1)
    db_session.add(child)
    db_session.commit()
    db_session.refresh(child)

    self_parent_response = client.put(
        f"/api/v1/catalog/categories/{root.id}",
        headers=auth_headers,
        json={
            "name": root.name,
            "description": root.description,
            "parent_id": root.id,
            "level": root.level,
        },
    )
    assert self_parent_response.status_code == 400
    assert "own parent" in self_parent_response.json()["detail"]

    cycle_response = client.put(
        f"/api/v1/catalog/categories/{root.id}",
        headers=auth_headers,
        json={
            "name": root.name,
            "description": root.description,
            "parent_id": child.id,
            "level": root.level,
        },
    )
    assert cycle_response.status_code == 400
    assert "cycle" in cycle_response.json()["detail"]


def test_get_categories_handles_existing_cyclic_links(client, db_session, auth_headers):
    category_a = PricingCategory(name="Cycle A", level=0)
    category_b = PricingCategory(name="Cycle B", level=0)
    db_session.add_all([category_a, category_b])
    db_session.commit()
    db_session.refresh(category_a)
    db_session.refresh(category_b)

    category_a.parent_id = category_b.id
    category_b.parent_id = category_a.id
    db_session.commit()

    response = client.get("/api/v1/catalog/categories", headers=auth_headers)
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, list)
    assert all("children" in item for item in payload)