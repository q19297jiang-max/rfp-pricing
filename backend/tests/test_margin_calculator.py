"""Unit tests for the margin calculation service."""
from decimal import Decimal
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.models import User, RoleEnum
from app.main import app

from app.services.margin_calculator import apply_margin_rules, calculate_quotation_totals
from app.models import (
    MarginRule,
    MarginRuleBinding,
    MarginRuleStatusEnum,
    MarginRuleTargetTypeEnum,
    Project,
    Quotation,
    QuotationLineItem,
)
from app.core.security import create_access_token, get_password_hash


# --- shared fixtures --------------------------------------------------------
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
        username="marginuser",
        email="margin@example.com",
        hashed_password=get_password_hash("testpass"),
        role=RoleEnum.ADMIN,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user



def test_calculate_quotation_totals_basic():
    result = calculate_quotation_totals(
        subtotal=Decimal("1000"),
        discount_pct=Decimal("10"),
        base_margin_pct=Decimal("20"),
        context={},
        db=None,
    )

    # system-generated price is base subtotal; subtotal applies margin; final applies discount
    assert result["price_before_discount"] == Decimal("1000")
    assert result["subtotal"] == Decimal("1200")
    assert result["total_price"] == Decimal("1080")
    assert result["margin_percentage"] == Decimal("20")
    assert result["gross_margin"] == Decimal("80")


def test_calculate_quotation_totals_otc_mrc_duration_formula():
    result = calculate_quotation_totals(
        subtotal=None,
        otc_amount=Decimal("1000"),
        mrc_amount=Decimal("200"),
        contract_duration_years=5,
        discount_pct=Decimal("0"),
        base_margin_pct=Decimal("10"),
        context={},
        db=None,
    )

    assert result["price_before_discount"] == Decimal("13000")
    assert result["subtotal"] == Decimal("14300")
    assert result["total_price"] == Decimal("14300")
    assert result["gross_margin"] == Decimal("1300")


def test_apply_margin_rules_no_db():
    # when no database session is passed, rules are not applied
    assert apply_margin_rules(Decimal("5"), {}, db=None) == Decimal("5")


def test_apply_margin_rules_no_match(db_session):
    # create a rule that doesn't match
    rule = MarginRule(
        rule_name="mismatch",
        priority=10,
        conditions={"region": "EU"},
        action={"markup_percentage": 30},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1)
    )
    db_session.add(rule)
    db_session.commit()

    assert apply_margin_rules(Decimal("5"), {"region": "US"}, db_session) == Decimal("5")


def test_apply_margin_rules_with_match(db_session):
    # rule with high priority should override
    rule1 = MarginRule(
        rule_name="low-priority",
        priority=1,
        conditions={"region": "US"},
        action={"markup_percentage": 25},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1)
    )
    rule2 = MarginRule(
        rule_name="high-priority",
        priority=10,
        conditions={"region": "US"},
        action={"margin_percentage": 30},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1)
    )
    db_session.add_all([rule1, rule2])
    db_session.commit()

    # since rule2 has higher priority, its action should win
    assert apply_margin_rules(Decimal("5"), {"region": "US"}, db_session) == Decimal("30")


def test_integration_quotation_recalc_with_rule(client, db_session, test_user):
    # set up a margin rule that will apply to quotations in region "APAC"
    rule = MarginRule(
        rule_name="apac-rule",
        priority=5,
        conditions={"region": "APAC"},
        action={"markup_percentage": 40},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1)
    )
    db_session.add(rule)
    db_session.commit()

    # create a project in APAC and a quotation with a base margin of 15%
    project = Project(
        name="Test project",
        customer_name="Customer",
        region="APAC",
        opportunity_type="New Business",
        owner_id=test_user.id,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)

    # create quotation using API client to trigger recalculation
    headers = {
        "Authorization": f"Bearer {create_access_token(data={'sub': str(test_user.id)})}"
    }
    # create quotation
    response = client.post(
        "/api/v1/quotations",
        headers=headers,
        json={
            "project_id": project.id,
            "otc_amount": 1000,
            "mrc_amount": 0,
            "contract_duration_years": 5,
            "discount_percentage": 0,
            "margin_percentage": 15,
            "currency": "USD",
            "status": "draft",
            "line_items": [
                {"name": "Item1", "quantity": 1, "unit_price": 1000, "cost_type": "hardware"}
            ],
        },
    )
    assert response.status_code == 201
    data = response.json()
    # generated price is OTC + MRC*duration => 1000; subtotal applies margin => 1400
    assert Decimal(str(data["price_before_discount"])) == Decimal("1000")
    assert Decimal(str(data["subtotal"])) == Decimal("1400")
    assert Decimal(str(data["total_price"])) == Decimal("1400")
    assert Decimal(str(data["margin_percentage"])) == Decimal("40")


def test_apply_margin_rules_binding_scope_precedence(db_session, test_user):
    project_id = 101
    quotation_id = 202

    global_rule = MarginRule(
        rule_name="global-set-20",
        priority=1,
        conditions={"region": "US"},
        action={"margin_percentage": 20},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    project_rule = MarginRule(
        rule_name="project-set-30",
        priority=1,
        conditions={"region": "US"},
        action={"margin_percentage": 30},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    quotation_rule = MarginRule(
        rule_name="quotation-set-45",
        priority=1,
        conditions={"region": "US"},
        action={"margin_percentage": 45},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    db_session.add_all([global_rule, project_rule, quotation_rule])
    db_session.flush()

    db_session.add_all(
        [
            MarginRuleBinding(
                rule_id=global_rule.id,
                target_type=MarginRuleTargetTypeEnum.GLOBAL,
                target_id=None,
                is_enabled=True,
                active_from=datetime.now(UTC) - timedelta(days=1),
                created_by=test_user.id,
            ),
            MarginRuleBinding(
                rule_id=project_rule.id,
                target_type=MarginRuleTargetTypeEnum.PROJECT,
                target_id=project_id,
                is_enabled=True,
                active_from=datetime.now(UTC) - timedelta(days=1),
                created_by=test_user.id,
            ),
            MarginRuleBinding(
                rule_id=quotation_rule.id,
                target_type=MarginRuleTargetTypeEnum.QUOTATION,
                target_id=quotation_id,
                is_enabled=True,
                active_from=datetime.now(UTC) - timedelta(days=1),
                created_by=test_user.id,
            ),
        ]
    )
    db_session.commit()

    result = apply_margin_rules(
        Decimal("5"),
        {"region": "US"},
        db_session,
        project_id=project_id,
        quotation_id=quotation_id,
    )
    assert result == Decimal("45")


def test_apply_margin_rules_binding_composition_phases(db_session, test_user):
    quotation_id = 303
    creator_id = test_user.id

    add_rule = MarginRule(
        rule_name="add-5",
        priority=10,
        conditions={"region": "US"},
        action={"add_margin_percentage": 5},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    sub_rule = MarginRule(
        rule_name="sub-3",
        priority=9,
        conditions={"region": "US"},
        action={"subtract_margin_percentage": 3},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    min_rule = MarginRule(
        rule_name="min-15",
        priority=8,
        conditions={"region": "US"},
        action={"min_margin_percentage": 15},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    max_rule = MarginRule(
        rule_name="max-14",
        priority=7,
        conditions={"region": "US"},
        action={"max_margin_percentage": 14},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    set_rule = MarginRule(
        rule_name="set-22",
        priority=6,
        conditions={"region": "US"},
        action={"margin_percentage": 22},
        is_active=True,
        status=MarginRuleStatusEnum.RELEASED,
        active_from=datetime.now(UTC) - timedelta(days=1),
    )
    db_session.add_all([add_rule, sub_rule, min_rule, max_rule, set_rule])
    db_session.flush()

    for rule in [add_rule, sub_rule, min_rule, max_rule, set_rule]:
        db_session.add(
            MarginRuleBinding(
                rule_id=rule.id,
                target_type=MarginRuleTargetTypeEnum.QUOTATION,
                target_id=quotation_id,
                is_enabled=True,
                active_from=datetime.now(UTC) - timedelta(days=1),
                created_by=creator_id,
            )
        )

    db_session.commit()

    result = apply_margin_rules(
        Decimal("10"),
        {"region": "US"},
        db_session,
        quotation_id=quotation_id,
    )

    # Phase order: add/sub => 12, clamp(min/max) => 14, set override => 22
    assert result == Decimal("22")


