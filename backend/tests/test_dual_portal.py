"""
Tests for the dual-portal RFP platform feature:
  - require_bank_role / require_vendor_role guards
  - GET /api/v1/projects/?side= filter
  - GET /api/v1/vendor/invitations
  - GET /api/v1/vendor/invitations/{id}  (auto-marks as viewed)
  - POST /api/v1/vendor/invitations/{id}/accept  (idempotent vendor project creation)
  - GET /api/v1/vendor/projects
  - GET /api/v1/vendor/bid-status
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.models import Project, RoleEnum, User
from app.models.bank_side import RfpInvitation

# ---------------------------------------------------------------
# DB / Client fixtures
# ---------------------------------------------------------------

TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

_user_counter = [0]  # mutable counter for unique usernames


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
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


# ---------------------------------------------------------------
# Helper factories
# ---------------------------------------------------------------

def _unique_name(prefix: str) -> str:
    _user_counter[0] += 1
    return f"{prefix}_{_user_counter[0]}"


def _register_and_login(client: TestClient, username: str, role: str) -> tuple[str, int]:
    """Register a user via the API and return (token, user_id)."""
    reg = client.post("/api/v1/auth/register", json={
        "username": username,
        "email": f"{username}@test.com",
        "password": "TestPass123",
        "role": role,
    })
    assert reg.status_code == 201, f"Register failed [{reg.status_code}]: {reg.text}"

    login = client.post("/api/v1/auth/login", json={
        "username": username,
        "password": "TestPass123",
    })
    assert login.status_code == 200, f"Login failed [{login.status_code}]: {login.text}"
    body = login.json()
    return body["access_token"], body["user"]["id"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_bank_project(db, owner_id: int, name: str = "Bank RFP Project") -> Project:
    p = Project(
        name=name,
        customer_name="Test Bank Corp",
        region="SG",
        opportunity_type="RFP",
        rfp_pricing_model="managed_service",
        side="bank",
        owner_id=owner_id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _create_vendor_project(db, owner_id: int, rfp_project_id: int, name: str = "Vendor Project") -> Project:
    p = Project(
        name=name,
        customer_name="Test Bank Corp",
        region="SG",
        opportunity_type="RFP",
        rfp_pricing_model="managed_service",
        side="vendor",
        rfp_project_id=rfp_project_id,
        vendor_user_id=owner_id,
        owner_id=owner_id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _create_invitation(db, project_id: int, supplier_id: int, status: str = "sent") -> RfpInvitation:
    inv = RfpInvitation(
        project_id=project_id,
        supplier_id=supplier_id,
        status=status,
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    return inv


# ================================================================
# 1. ROLE GUARDS
# ================================================================

class TestRequireBankRole:
    """Bank-side endpoints must reject vendor roles (403) and accept bank roles."""

    def test_bank_user_can_access_projects_endpoint(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bank"), "bank_user")
        resp = client.get("/api/v1/projects/", headers=_auth(token))
        assert resp.status_code == 200

    def test_admin_can_access_projects_endpoint(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("admin"), "admin")
        resp = client.get("/api/v1/projects/", headers=_auth(token))
        assert resp.status_code == 200

    def test_finance_can_access_projects_endpoint(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("finance"), "finance")
        resp = client.get("/api/v1/projects/", headers=_auth(token))
        assert resp.status_code == 200

    def test_bank_executive_can_access_projects_endpoint(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bankexec"), "bank_executive")
        resp = client.get("/api/v1/projects/", headers=_auth(token))
        assert resp.status_code == 200

    def test_sales_cannot_access_bank_rfp_publish(self, client, db_session):
        """Sales user hitting a bank-only endpoint should get 403."""
        sales_token, _ = _register_and_login(client, _unique_name("sales"), "sales")

        # POST /api/v1/bank/rfp/publish requires bank role
        resp = client.post(
            "/api/v1/bank/rfp/publish",
            headers=_auth(sales_token),
            json={"project_id": 9999, "supplier_ids": [], "deadline": None,
                  "budget_visibility": "hidden"},
        )
        assert resp.status_code == 403

    def test_architect_cannot_access_bank_benchmarks(self, client, db_session):
        arch_token, _ = _register_and_login(client, _unique_name("arch"), "architect")
        resp = client.get("/api/v1/bank/benchmarks/projects", headers=_auth(arch_token))
        assert resp.status_code == 403


class TestRequireVendorRole:
    """Vendor endpoints must reject bank roles (403) and accept vendor roles."""

    def test_sales_can_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("sales"), "sales")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 200

    def test_architect_can_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("arch"), "architect")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 200

    def test_admin_can_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("admin"), "admin")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 200

    def test_bank_user_cannot_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bank"), "bank_user")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 403

    def test_finance_cannot_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("finance"), "finance")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 403

    def test_bank_executive_cannot_access_vendor_invitations(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bankexec"), "bank_executive")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 403

    def test_unauthenticated_cannot_access_vendor_invitations(self, client, db_session):
        resp = client.get("/api/v1/vendor/invitations")
        assert resp.status_code == 401


# ================================================================
# 2. GET /api/v1/projects/?side= FILTER
# ================================================================

class TestProjectSideFilter:
    """Verify that the ?side= query param correctly filters projects."""

    def test_side_bank_returns_only_bank_projects(self, client, db_session):
        token, uid = _register_and_login(client, _unique_name("admin"), "admin")
        _create_bank_project(db_session, uid, "Bank Project")
        _create_vendor_project(db_session, uid,
                               rfp_project_id=_create_bank_project(db_session, uid, "VP Source").id,
                               name="Vendor Project")

        resp = client.get("/api/v1/projects/?side=bank", headers=_auth(token))
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert any("Bank Project" == n for n in names)
        assert "Vendor Project" not in names

    def test_side_vendor_returns_only_vendor_projects(self, client, db_session):
        token, uid = _register_and_login(client, _unique_name("admin"), "admin")
        _create_bank_project(db_session, uid, "Only Bank")
        src = _create_bank_project(db_session, uid, "VP Source B")
        _create_vendor_project(db_session, uid, rfp_project_id=src.id, name="Only Vendor")

        resp = client.get("/api/v1/projects/?side=vendor", headers=_auth(token))
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert "Only Vendor" in names
        assert "Only Bank" not in names

    def test_no_side_param_returns_all_accessible_projects(self, client, db_session):
        token, uid = _register_and_login(client, _unique_name("admin"), "admin")
        _create_bank_project(db_session, uid, "All Bank")
        src = _create_bank_project(db_session, uid, "VP Source C")
        _create_vendor_project(db_session, uid, rfp_project_id=src.id, name="All Vendor")

        resp = client.get("/api/v1/projects/", headers=_auth(token))
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert "All Bank" in names
        assert "All Vendor" in names

    def test_vendor_user_only_sees_own_vendor_projects(self, client, db_session):
        """A sales user should only see their own vendor-side projects."""
        _, bank_uid = _register_and_login(client, _unique_name("bowner"), "bank_user")
        token_a, uid_a = _register_and_login(client, _unique_name("sales"), "sales")
        _, uid_b = _register_and_login(client, _unique_name("sales"), "sales")

        src = _create_bank_project(db_session, bank_uid, "Shared Source")
        _create_vendor_project(db_session, uid_a, rfp_project_id=src.id, name="My Vendor Project")
        _create_vendor_project(db_session, uid_b, rfp_project_id=src.id, name="Other Vendor Project")

        resp = client.get("/api/v1/projects/?side=vendor", headers=_auth(token_a))
        assert resp.status_code == 200
        names = [p["name"] for p in resp.json()]
        assert "My Vendor Project" in names
        assert "Other Vendor Project" not in names


# ================================================================
# 3. VENDOR INVITATIONS
# ================================================================

class TestVendorInvitations:
    """Tests for GET /vendor/invitations and GET /vendor/invitations/{id}."""

    def test_list_invitations_empty(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("sales"), "sales")
        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_invitations_returns_own_invitations_only(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token_a, uid_a = _register_and_login(client, _unique_name("salesA"), "sales")
        _, uid_b = _register_and_login(client, _unique_name("salesB"), "sales")

        p1 = _create_bank_project(db_session, bank_uid, "RFP for A")
        p2 = _create_bank_project(db_session, bank_uid, "RFP for B")
        inv_a = _create_invitation(db_session, p1.id, uid_a)
        _create_invitation(db_session, p2.id, uid_b)

        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token_a))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["id"] == inv_a.id
        assert data[0]["project_id"] == p1.id

    def test_list_invitations_includes_bank_project_info(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid, "Featured RFP")
        _create_invitation(db_session, p.id, uid)

        resp = client.get("/api/v1/vendor/invitations", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["bank_project"]["name"] == "Featured RFP"
        assert data[0]["bank_project"]["customer_name"] == "Test Bank Corp"

    def test_get_invitation_detail_404_for_wrong_user(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        _, uid_a = _register_and_login(client, _unique_name("salesA"), "sales")
        token_b, _ = _register_and_login(client, _unique_name("salesB"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid_a)

        resp = client.get(f"/api/v1/vendor/invitations/{inv.id}", headers=_auth(token_b))
        assert resp.status_code == 404

    def test_get_invitation_marks_as_viewed(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid, status="sent")
        assert inv.status == "sent"

        resp = client.get(f"/api/v1/vendor/invitations/{inv.id}", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["status"] == "viewed"

    def test_get_invitation_includes_vendor_project_id_when_exists(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid, "Linked RFP")
        inv = _create_invitation(db_session, p.id, uid)
        vp = _create_vendor_project(db_session, uid, rfp_project_id=p.id, name="Linked RFP")

        resp = client.get(f"/api/v1/vendor/invitations/{inv.id}", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["vendor_project_id"] == vp.id

    def test_get_invitation_vendor_project_id_none_when_not_accepted(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid)

        resp = client.get(f"/api/v1/vendor/invitations/{inv.id}", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json()["vendor_project_id"] is None


# ================================================================
# 4. ACCEPT INVITATION
# ================================================================

class TestAcceptInvitation:
    """Tests for POST /vendor/invitations/{id}/accept."""

    def test_accept_creates_vendor_project(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid, "Accept Test RFP")
        inv = _create_invitation(db_session, p.id, uid)

        resp = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["created"] is True
        assert isinstance(data["vendor_project_id"], int)
        assert data["invitation_status"] == "accepted"

        vp = db_session.query(Project).filter(Project.id == data["vendor_project_id"]).first()
        assert vp is not None
        assert vp.side == "vendor"
        assert vp.rfp_project_id == p.id
        assert vp.vendor_user_id == uid
        assert vp.name == "Accept Test RFP"

    def test_accept_is_idempotent(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid, "Idempotent RFP")
        inv = _create_invitation(db_session, p.id, uid)

        first = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token))
        assert first.status_code == 200
        assert first.json()["created"] is True
        vp_id_1 = first.json()["vendor_project_id"]

        second = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token))
        assert second.status_code == 200
        assert second.json()["created"] is False
        assert second.json()["vendor_project_id"] == vp_id_1

    def test_accept_marks_invitation_accepted(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid)

        client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token))

        db_session.refresh(inv)
        assert inv.status == "accepted"

    def test_accept_404_for_wrong_user(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        _, uid_a = _register_and_login(client, _unique_name("salesA"), "sales")
        token_b, _ = _register_and_login(client, _unique_name("salesB"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid_a)

        resp = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token_b))
        assert resp.status_code == 404

    def test_bank_user_cannot_accept_invitation(self, client, db_session):
        bank_token, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        _, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid)
        inv = _create_invitation(db_session, p.id, uid)

        resp = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(bank_token))
        assert resp.status_code == 403

    def test_accept_copies_volume_metrics_from_bank_project(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p = _create_bank_project(db_session, bank_uid, "Volume Test RFP")
        # Set volume metrics on the bank project
        p.card_volume_forecast_5y = 500000
        p.transaction_volume_forecast_5y = 12000000
        db_session.commit()

        inv = _create_invitation(db_session, p.id, uid)
        resp = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept", headers=_auth(token))
        assert resp.status_code == 200

        vp = db_session.query(Project).filter(Project.id == resp.json()["vendor_project_id"]).first()
        assert float(vp.card_volume_forecast_5y) == 500000
        assert float(vp.transaction_volume_forecast_5y) == 12000000


# ================================================================
# 5. VENDOR PROJECTS LIST
# ================================================================

class TestVendorProjects:
    """Tests for GET /vendor/projects."""

    def test_list_vendor_projects_empty(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("sales"), "sales")
        resp = client.get("/api/v1/vendor/projects", headers=_auth(token))
        assert resp.status_code == 200
        assert resp.json() == []

    def test_list_vendor_projects_returns_own_only(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token_a, uid_a = _register_and_login(client, _unique_name("salesA"), "sales")
        _, uid_b = _register_and_login(client, _unique_name("salesB"), "sales")

        src = _create_bank_project(db_session, bank_uid, "Shared src")
        _create_vendor_project(db_session, uid_a, rfp_project_id=src.id, name="My VP")
        _create_vendor_project(db_session, uid_b, rfp_project_id=src.id, name="Other VP")

        resp = client.get("/api/v1/vendor/projects", headers=_auth(token_a))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["name"] == "My VP"

    def test_vendor_projects_includes_rfp_project_id(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        src = _create_bank_project(db_session, bank_uid, "Source RFP")
        vp = _create_vendor_project(db_session, uid, rfp_project_id=src.id, name="Source RFP")

        resp = client.get("/api/v1/vendor/projects", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["rfp_project_id"] == src.id

    def test_bank_user_cannot_access_vendor_projects(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bank"), "bank_user")
        resp = client.get("/api/v1/vendor/projects", headers=_auth(token))
        assert resp.status_code == 403


# ================================================================
# 6. BID STATUS
# ================================================================

class TestBidStatus:
    """Tests for GET /vendor/bid-status."""

    def test_bid_status_empty(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("sales"), "sales")
        resp = client.get("/api/v1/vendor/bid-status", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["invitations"]["total"] == 0
        assert data["bids"]["total"] == 0

    def test_bid_status_counts_open_invitations(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        p1 = _create_bank_project(db_session, bank_uid, "RFP 1")
        p2 = _create_bank_project(db_session, bank_uid, "RFP 2")
        p3 = _create_bank_project(db_session, bank_uid, "RFP 3")

        _create_invitation(db_session, p1.id, uid, status="sent")    # open
        _create_invitation(db_session, p2.id, uid, status="viewed")  # open
        _create_invitation(db_session, p3.id, uid, status="accepted")  # not open

        resp = client.get("/api/v1/vendor/bid-status", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["invitations"]["open"] == 2
        assert data["invitations"]["accepted"] == 1
        assert data["invitations"]["total"] == 3

    def test_bid_status_counts_vendor_projects(self, client, db_session):
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        src = _create_bank_project(db_session, bank_uid, "Bid Source")
        _create_vendor_project(db_session, uid, rfp_project_id=src.id, name="Draft Bid")

        resp = client.get("/api/v1/vendor/bid-status", headers=_auth(token))
        assert resp.status_code == 200
        data = resp.json()
        assert data["bids"]["total"] == 1
        assert data["bids"]["draft"] >= 1

    def test_bid_status_bank_user_gets_403(self, client, db_session):
        token, _ = _register_and_login(client, _unique_name("bank"), "bank_user")
        resp = client.get("/api/v1/vendor/bid-status", headers=_auth(token))
        assert resp.status_code == 403

    def test_bid_status_isolates_by_user(self, client, db_session):
        """Vendor A's bid status should not include Vendor B's data."""
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        token_a, uid_a = _register_and_login(client, _unique_name("salesA"), "sales")
        _, uid_b = _register_and_login(client, _unique_name("salesB"), "sales")

        p1 = _create_bank_project(db_session, bank_uid, "A's RFP")
        p2 = _create_bank_project(db_session, bank_uid, "B's RFP")
        _create_invitation(db_session, p1.id, uid_a, status="sent")
        _create_invitation(db_session, p2.id, uid_b, status="sent")

        resp = client.get("/api/v1/vendor/bid-status", headers=_auth(token_a))
        data = resp.json()
        assert data["invitations"]["total"] == 1  # only A's invitation


# ================================================================
# 7. INTEGRATION: full invitation → accept → vendor project flow
# ================================================================

class TestFullVendorFlow:
    """End-to-end: bank creates project → invites vendor → vendor accepts → vendor project created."""

    def test_full_invitation_to_project_flow(self, client, db_session):
        # Setup users
        _, bank_uid = _register_and_login(client, _unique_name("bank"), "bank_user")
        sales_token, uid = _register_and_login(client, _unique_name("sales"), "sales")

        # Bank creates project and sends invitation
        bank_proj = _create_bank_project(db_session, bank_uid, "Full Flow RFP")
        inv = _create_invitation(db_session, bank_proj.id, uid)

        # 1. Vendor lists invitations — sees the invitation
        list_resp = client.get("/api/v1/vendor/invitations", headers=_auth(sales_token))
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 1

        # 2. Vendor views invitation — status changes to viewed
        view_resp = client.get(f"/api/v1/vendor/invitations/{inv.id}", headers=_auth(sales_token))
        assert view_resp.status_code == 200
        assert view_resp.json()["status"] == "viewed"
        assert view_resp.json()["vendor_project_id"] is None  # not accepted yet

        # 3. Vendor accepts invitation — vendor project is created
        accept_resp = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept",
                                  headers=_auth(sales_token))
        assert accept_resp.status_code == 200
        vp_id = accept_resp.json()["vendor_project_id"]
        assert vp_id is not None
        assert accept_resp.json()["created"] is True

        # 4. Vendor views invitation again — now has vendor_project_id
        view_resp2 = client.get(f"/api/v1/vendor/invitations/{inv.id}",
                                headers=_auth(sales_token))
        assert view_resp2.status_code == 200
        assert view_resp2.json()["vendor_project_id"] == vp_id

        # 5. Vendor project appears in vendor project list
        proj_list_resp = client.get("/api/v1/vendor/projects", headers=_auth(sales_token))
        assert proj_list_resp.status_code == 200
        project_ids = [p["id"] for p in proj_list_resp.json()]
        assert vp_id in project_ids

        # 6. Bid status reflects the new data
        bid_resp = client.get("/api/v1/vendor/bid-status", headers=_auth(sales_token))
        assert bid_resp.status_code == 200
        bid_data = bid_resp.json()
        assert bid_data["bids"]["total"] == 1
        assert bid_data["invitations"]["accepted"] == 1

        # 7. Calling accept again is idempotent
        second_accept = client.post(f"/api/v1/vendor/invitations/{inv.id}/accept",
                                    headers=_auth(sales_token))
        assert second_accept.status_code == 200
        assert second_accept.json()["created"] is False
        assert second_accept.json()["vendor_project_id"] == vp_id
