"""Integration tests: complete estimation → approval → RFP → vendor selection workflow.

These tests exercise the full bank-side workflow end-to-end using the
real FastAPI application, in-memory SQLite, and the real service layer.
All AI calls are mocked to avoid Ollama dependency in CI.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.core.database import Base, get_db
from app.core.security import get_password_hash as hash_password
from app.models import User, Project, Quotation, QuotationLineItem
from app.models.bank_side import (
    ProjectBaseline,
    VendorProposalAssessment,
    RfpInvitation,
)
from app.services.notification_service import NotificationService, NotificationEvent

# ---------------------------------------------------------------------------
# DB fixture — isolated in-memory SQLite per test module
# ---------------------------------------------------------------------------

SQLALCHEMY_TEST_URL = "sqlite:///:memory:"

engine_test = create_engine(
    SQLALCHEMY_TEST_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,  # Ensures all connections share the same in-memory DB
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_test)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()



@pytest.fixture(scope="module", autouse=True)
def create_tables():
    Base.metadata.create_all(bind=engine_test)
    # Ensure the override is active for the whole module (other tests may clear it)
    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(bind=engine_test)


@pytest.fixture(autouse=True)
def clear_notifications():
    """Reset the notification queue before each test."""
    NotificationService.clear_sent()
    yield


# ---------------------------------------------------------------------------
# User fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def db():
    session = TestingSessionLocal()
    yield session
    session.close()


@pytest.fixture(scope="module")
def bank_user(db):
    user = User(
        username="bankuser",
        email="bank@test.com",
        hashed_password=hash_password("password"),
        role="bank_user",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture(scope="module")
def architect_user(db):
    user = User(
        username="architect",
        email="arch@test.com",
        hashed_password=hash_password("password"),
        role="architect",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture(scope="module")
def executive_user(db):
    user = User(
        username="executive",
        email="exec@test.com",
        hashed_password=hash_password("password"),
        role="bank_executive",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture(scope="module")
def supplier_user(db):
    user = User(
        username="supplier_co",
        email="supplier@vendor.com",
        hashed_password=hash_password("password"),
        role="sales",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ---------------------------------------------------------------------------
# Auth helper
# ---------------------------------------------------------------------------

client = TestClient(app)


def _login(username: str, password: str = "password") -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return resp.json()["access_token"]


# ---------------------------------------------------------------------------
# Helper: create a project directly in DB
# ---------------------------------------------------------------------------

def _make_project(db, owner_id: int, name: str = "Test Project") -> Project:
    project = Project(
        name=name,
        customer_name="Test Bank",
        rfp_pricing_model="managed_service",
        status="draft",
        owner_id=owner_id,
        organization_type="bank",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


# ===========================================================================
# Test: Notification Service Unit Tests
# ===========================================================================

class TestNotificationService:
    """Unit tests for the notification service (no HTTP layer)."""

    @pytest.mark.asyncio
    async def test_baseline_submitted_queues_notification(self):
        """Submitting a baseline should queue an email for approvers."""
        svc = NotificationService()
        record = await svc.baseline_submitted(
            approver_email="arch@test.com",
            approver_name="Alice Architect",
            project_id=1,
            project_name="Card Launch",
            baseline_name="Baseline v1",
            estimated_cost=1_500_000,
            submitter_name="Bob Bank",
        )
        assert record.delivered is True
        assert record.event == NotificationEvent.BASELINE_SUBMITTED
        assert "arch@test.com" in record.recipient_email
        assert "1,500,000" in record.body_html

    @pytest.mark.asyncio
    async def test_baseline_approved_technical_targets_executives(self):
        svc = NotificationService()
        record = await svc.baseline_approved_technical(
            executive_email="cfo@bank.com",
            executive_name="CFO",
            project_id=2,
            project_name="Wallet Launch",
            baseline_name="Baseline v2",
            estimated_cost=800_000,
            technical_approver_name="Alice Architect",
            technical_comments="All good",
        )
        assert record.event == NotificationEvent.BASELINE_APPROVED_TECHNICAL
        assert record.delivered is True
        assert "cfo@bank.com" == record.recipient_email

    @pytest.mark.asyncio
    async def test_baseline_approved_final_notifies_owner(self):
        svc = NotificationService()
        record = await svc.baseline_approved_final(
            owner_email="owner@bank.com",
            owner_name="Owner",
            project_id=3,
            project_name="Core Banking",
            baseline_name="Baseline v1",
            estimated_cost=2_000_000,
            executive_approver_name="CFO",
        )
        assert record.event == NotificationEvent.BASELINE_APPROVED_FINAL
        assert "Publish RFP" in record.body_html

    @pytest.mark.asyncio
    async def test_baseline_rejected_notifies_owner(self):
        svc = NotificationService()
        record = await svc.baseline_rejected(
            owner_email="owner@bank.com",
            owner_name="Owner",
            project_id=4,
            project_name="Card Launch",
            baseline_name="Baseline v1",
            stage="technical",
            rejector_name="Alice",
            reason="Scope too broad",
        )
        assert record.event == NotificationEvent.BASELINE_REJECTED
        assert "Scope too broad" in record.body_html

    @pytest.mark.asyncio
    async def test_baseline_changes_requested(self):
        svc = NotificationService()
        record = await svc.baseline_changes_requested(
            owner_email="owner@bank.com",
            owner_name="Owner",
            project_id=5,
            project_name="Mobile Banking",
            baseline_name="Baseline v1",
            stage="executive",
            reviewer_name="CFO",
            change_details="Please re-estimate team size",
        )
        assert record.event == NotificationEvent.BASELINE_CHANGES_REQUESTED
        assert "re-estimate team size" in record.body_html

    @pytest.mark.asyncio
    async def test_rfp_invitation_sent(self):
        svc = NotificationService()
        record = await svc.rfp_invitation_sent(
            supplier_email="vendor@company.com",
            supplier_name="ACME Corp",
            project_id=1,
            project_name="Card Launch",
            customer_name="First National Bank",
            project_type="credit_card",
            rfp_deadline="2026-06-01",
        )
        assert record.event == NotificationEvent.RFP_INVITATION_SENT
        assert "ACME Corp" in record.body_html
        assert "2026-06-01" in record.body_html

    @pytest.mark.asyncio
    async def test_rfp_deadline_reminder(self):
        svc = NotificationService()
        record = await svc.rfp_deadline_reminder(
            supplier_email="v@v.com",
            supplier_name="Vendor",
            project_id=1,
            project_name="Test",
            rfp_deadline="2026-05-01",
            days_left=3,
        )
        assert "3" in record.body_html
        assert record.event == NotificationEvent.RFP_DEADLINE_REMINDER

    @pytest.mark.asyncio
    async def test_vendor_selected(self):
        svc = NotificationService()
        record = await svc.vendor_selected(
            vendor_email="winner@vendor.com",
            vendor_name="Winner Corp",
            project_id=10,
            project_name="Card Launch",
            justification="Best technical score",
        )
        assert record.event == NotificationEvent.VENDOR_SELECTED
        assert "Congratulations" in record.body_html

    @pytest.mark.asyncio
    async def test_vendor_not_selected(self):
        svc = NotificationService()
        record = await svc.vendor_not_selected(
            vendor_email="loser@vendor.com",
            vendor_name="Runner Up Inc",
            project_id=10,
            project_name="Card Launch",
        )
        assert record.event == NotificationEvent.VENDOR_NOT_SELECTED

    @pytest.mark.asyncio
    async def test_notify_many_sends_to_all_recipients(self):
        svc = NotificationService()
        recipients = [
            {"email": "a@a.com", "name": "Alice"},
            {"email": "b@b.com", "name": "Bob"},
            {"email": "c@c.com", "name": "Carol"},
        ]
        records = await svc.rfp_closed(
            recipients=recipients,
            project_id=99,
            project_name="Big Project",
            response_count=5,
        )
        assert len(records) == 3
        emails = {r.recipient_email for r in records}
        assert emails == {"a@a.com", "b@b.com", "c@c.com"}

    def test_get_sent_returns_notifications(self):
        svc = NotificationService()
        asyncio.run(
            svc.notify(
                event=NotificationEvent.RFP_PUBLISHED,
                recipient_email="x@x.com",
                recipient_name="X",
                context={"project_id": 1, "project_name": "P", "supplier_name": "X",
                         "customer_name": "C", "project_type": "t", "rfp_deadline": None},
            )
        )
        sent = NotificationService.get_sent_for_email("x@x.com")
        assert len(sent) >= 1

    def test_get_sent_for_event(self):
        svc = NotificationService()
        asyncio.run(
            svc.vendor_not_selected(
                vendor_email="nope@v.com",
                vendor_name="Nope Inc",
                project_id=100,
                project_name="Project X",
            )
        )
        sent = NotificationService.get_sent_for_event(NotificationEvent.VENDOR_NOT_SELECTED)
        assert any(r.recipient_email == "nope@v.com" for r in sent)


# ===========================================================================
# Test: Full Estimation → Approval Workflow (service layer)
# ===========================================================================

class TestEstimationApprovalWorkflow:
    """Integration tests for the estimation and approval service layer."""

    def test_full_estimation_workflow(self, db, bank_user, architect_user, executive_user):
        """Create baseline → submit → technical approve → executive approve."""
        from app.services.state_machine_service import StateMachineService, ProjectState
        from app.services.baseline_service import baseline_service as svc

        project = _make_project(db, bank_user.id, "Estimation Integration Test")

        # 1. Create baseline
        baseline = svc.create_baseline(
            db=db,
            project_id=project.id,
            baseline_data={
                "baseline_name": "v1",
                "description": "Integration test baseline",
                "estimation_data": {
                    "project_type": "credit_card",
                    "volume_metrics": {"cards": 500000, "countries": 3},
                },
                "ai_prediction": {
                    "estimated_cost": 1200000,
                    "confidence": "high",
                    "cost_breakdown": {"hardware": 400000, "software": 500000, "project_management": 300000},
                },
                "submit_for_approval": False,
            },
            created_by=bank_user.id,
        )
        assert baseline.id is not None
        assert baseline.approval_stage == "technical"  # default

        # 2. Submit for technical review
        submitted = StateMachineService.submit_baseline_for_approval(
            db, baseline.id, bank_user.id
        )
        assert submitted.approval_stage == "technical"
        assert submitted.approval_status == "pending"

        # 3. Technical approval
        tech_approved = StateMachineService.approve_baseline(
            db, baseline.id, "technical", architect_user.id, comments="LGTM"
        )
        assert tech_approved.approval_stage == "executive"
        assert tech_approved.technical_approver_id == architect_user.id

        # 4. Executive approval
        exec_approved = StateMachineService.approve_baseline(
            db, baseline.id, "executive", executive_user.id, comments="Approved"
        )
        assert exec_approved.approval_stage == "approved"
        assert exec_approved.approval_status == "approved"
        assert exec_approved.executive_approver_id == executive_user.id

        # 5. Project state should now reflect approved baseline
        state = StateMachineService.get_project_state(db, project.id)
        assert state in (
            ProjectState.BASELINE_APPROVED,
            ProjectState.RFP_DRAFT,
        )

    def test_conflict_of_interest_prevented(self, db, bank_user):
        """A user who submitted the baseline cannot approve it themselves."""
        from app.services.state_machine_service import StateMachineService

        project = _make_project(db, bank_user.id, "COI Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="COI Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=500000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        # bank_user is not an architect so they shouldn't be able to approve anyway,
        # but if they were, the COI check would block them
        with pytest.raises(ValueError, match="cannot approve"):
            StateMachineService.approve_baseline(
                db, baseline.id, "technical", bank_user.id
            )

    def test_baseline_changes_requested_and_resubmit(
        self, db, bank_user, architect_user
    ):
        """Request changes → resubmit → back at technical stage."""
        from app.services.state_machine_service import StateMachineService

        project = _make_project(db, bank_user.id, "Changes Requested Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Changes Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=750000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        # Request changes
        changed = StateMachineService.request_baseline_changes(
            db, baseline.id, "technical", architect_user.id,
            changes="Need more detail on hardware costs"
        )
        assert changed.approval_stage == "changes_requested"
        assert changed.change_request_details == "Need more detail on hardware costs"

        # Resubmit
        resubmitted = StateMachineService.resubmit_baseline(db, baseline.id)
        assert resubmitted.approval_stage == "technical"
        assert resubmitted.approval_status == "pending"

    def test_baseline_rejected_stays_rejected(self, db, bank_user, architect_user):
        """Rejected baselines cannot be resubmitted."""
        from app.services.state_machine_service import StateMachineService

        project = _make_project(db, bank_user.id, "Rejection Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Rejected Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=500000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        rejected = StateMachineService.reject_baseline(
            db, baseline.id, "technical", architect_user.id,
            reason="Fundamentally flawed assumptions"
        )
        assert rejected.approval_stage == "rejected"
        assert rejected.approval_status == "rejected"

        # Rejected baselines cannot be resubmitted
        with pytest.raises(ValueError):
            StateMachineService.resubmit_baseline(db, baseline.id)


# ===========================================================================
# Test: RFP Publishing Workflow (service layer)
# ===========================================================================

class TestRFPPublishingWorkflow:
    """Integration tests for the RFP publishing workflow."""

    def test_publish_rfp_creates_invitations(self, db, bank_user, supplier_user, architect_user, executive_user):
        """Publishing an RFP should create invitation records."""
        from app.services.state_machine_service import StateMachineService, ProjectState

        project = _make_project(db, bank_user.id, "RFP Publish Test")

        # Set up an approved baseline
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Approved Baseline",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=1000000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        # Publish RFP
        updated = StateMachineService.publish_rfp(
            db=db,
            project_id=project.id,
            supplier_ids=[supplier_user.id],
            deadline="2026-07-01",
            budget_visibility="hidden",
            user_id=bank_user.id,
        )

        assert updated.rfp_status == "published"
        assert updated.published_to_suppliers is True

        # Verify invitation was created
        invitation = db.query(RfpInvitation).filter(
            RfpInvitation.project_id == project.id,
            RfpInvitation.supplier_id == supplier_user.id,
        ).first()
        assert invitation is not None
        assert invitation.status in ("pending", "sent")

    def test_cannot_publish_rfp_without_approved_baseline(self, db, bank_user):
        """Publishing RFP should fail if no approved baseline exists."""
        from app.services.state_machine_service import StateMachineService

        project = _make_project(db, bank_user.id, "No Baseline Test")

        with pytest.raises(ValueError, match="[Aa]pproved baseline"):
            StateMachineService.publish_rfp(
                db=db,
                project_id=project.id,
                supplier_ids=[],
                deadline="2026-07-01",
                budget_visibility="hidden",
                user_id=bank_user.id,
            )

    def test_project_state_after_rfp_publish(self, db, bank_user, supplier_user):
        """Project state should be RFP_PUBLISHED after publishing."""
        from app.services.state_machine_service import StateMachineService, ProjectState

        project = _make_project(db, bank_user.id, "State After Publish Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Approved",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=500000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        StateMachineService.publish_rfp(
            db=db,
            project_id=project.id,
            supplier_ids=[supplier_user.id],
            deadline="2026-08-01",
            budget_visibility="range",
            user_id=bank_user.id,
        )

        state = StateMachineService.get_project_state(db, project.id)
        assert state == ProjectState.RFP_PUBLISHED


# ===========================================================================
# Test: Vendor Selection Workflow (service layer)
# ===========================================================================

class TestVendorSelectionWorkflow:
    """Integration tests for vendor selection."""

    def test_select_vendor_updates_project(self, db, bank_user, supplier_user):
        """Selecting a vendor should update the project fields."""
        from app.services.state_machine_service import StateMachineService, ProjectState

        project = _make_project(db, bank_user.id, "Vendor Selection Test")

        # Create a quotation from the supplier
        quotation = Quotation(
            project_id=project.id,
            version_number=1,
            created_by=supplier_user.id,
            status="approved",
            total_price=950000,
        )
        db.add(quotation)
        db.commit()

        StateMachineService.select_vendor(
            db=db,
            project_id=project.id,
            quotation_id=quotation.id,
            vendor_id=supplier_user.id,
            justification="Best technical fit and competitive price",
            user_id=bank_user.id,
        )

        db.refresh(project)
        assert project.selected_vendor_id == supplier_user.id
        assert project.vendor_selection_date is not None
        assert "Best technical fit" in project.vendor_selection_justification

        state = StateMachineService.get_project_state(db, project.id)
        assert state == ProjectState.VENDOR_SELECTED


# ===========================================================================
# Test: Async AI Analysis (unit — mocked)
# ===========================================================================

class TestAsyncAIAnalysis:
    """Unit tests for the AI analysis Celery task."""

    def setup_method(self):
        """Redirect ai_tasks to use the test DB session factory."""
        import app.tasks.ai_tasks as ai_tasks_mod
        self._orig_session = ai_tasks_mod.SessionLocal
        ai_tasks_mod.SessionLocal = TestingSessionLocal

    def teardown_method(self):
        import app.tasks.ai_tasks as ai_tasks_mod
        ai_tasks_mod.SessionLocal = self._orig_session

    def test_run_quote_ai_analysis_with_mocked_llm(self, db, bank_user, supplier_user):
        """AI analysis task should persist results to the assessment row."""
        from app.tasks.ai_tasks import run_quote_ai_analysis

        project = _make_project(db, bank_user.id, "AI Analysis Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Approved",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=1_000_000,
            created_by=bank_user.id,
            ai_prediction={
                "cost_breakdown": {"hardware": 400000, "software": 600000},
            },
        )
        db.add(baseline)
        project.current_baseline_id = None  # will be set after commit
        db.commit()
        project.current_baseline_id = baseline.id
        db.commit()

        quotation = Quotation(
            project_id=project.id,
            version_number=1,
            created_by=supplier_user.id,
            status="approved",
            total_price=1_100_000,
        )
        db.add(quotation)
        db.commit()

        assessment = VendorProposalAssessment(
            project_id=project.id,
            quotation_id=quotation.id,
            assessed_by=bank_user.id,
            decision="pending",
        )
        db.add(assessment)
        db.commit()

        mock_analysis = {
            "total_price_vs_baseline": "above",
            "variance_percentage": 10.0,
            "variance_amount": 100000,
            "recommendation": "conditional",
            "justification": "Slightly above baseline but within risk tolerance",
            "risk_factors": [{"type": "price", "severity": "low", "description": "Minor overage"}],
            "anomalies": [],
            "missing_items": [],
            "strengths": ["Detailed breakdown provided"],
        }

        with patch(
            "app.tasks.ai_tasks.QuoteAnalyzer.analyze",
            new=AsyncMock(return_value=mock_analysis),
        ):
            result = run_quote_ai_analysis(
                quotation_id=quotation.id,
                assessment_id=assessment.id,
                baseline_id=baseline.id,
            )

        db.refresh(assessment)
        assert assessment.decision == "analyzed"
        assert assessment.recommendation == "conditional"
        assert assessment.overall_score is not None
        assert assessment.risk_level in ("low", "medium", "high")
        assert result["recommendation"] == "conditional"

    def test_run_quote_ai_analysis_fallback_on_llm_error(self, db, bank_user, supplier_user):
        """Task should still persist a result when LLM fails (rule-based fallback)."""
        from app.tasks.ai_tasks import run_quote_ai_analysis

        project = _make_project(db, bank_user.id, "AI Fallback Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Approved",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=800_000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        quotation = Quotation(
            project_id=project.id,
            version_number=1,
            created_by=supplier_user.id,
            status="approved",
            total_price=750_000,
        )
        db.add(quotation)
        db.commit()

        assessment = VendorProposalAssessment(
            project_id=project.id,
            quotation_id=quotation.id,
            assessed_by=bank_user.id,
            decision="pending",
        )
        db.add(assessment)
        db.commit()

        # Simulate LLM timeout — the QuoteAnalyzer falls back to rule-based
        async def llm_raises(*args, **kwargs):
            raise ConnectionError("LLM unavailable")

        with patch(
            "app.services.ai.analysis.llm_client.generate_json",
            new=AsyncMock(side_effect=ConnectionError("LLM unavailable")),
        ):
            result = run_quote_ai_analysis(
                quotation_id=quotation.id,
                assessment_id=assessment.id,
                baseline_id=baseline.id,
            )

        db.refresh(assessment)
        # Rule-based fallback should have populated the assessment
        assert assessment.decision == "analyzed"
        assert assessment.recommendation in ("recommended", "conditional", "not_recommended")

    def test_run_quote_ai_analysis_missing_quotation_raises(self, db, bank_user):
        """Task should raise (and retry) when quotation is not found."""
        from app.tasks.ai_tasks import run_quote_ai_analysis
        from celery.exceptions import Retry

        # Use a non-existent quotation ID
        assessment = VendorProposalAssessment(
            project_id=1,
            quotation_id=99999,
            assessed_by=bank_user.id,
            decision="pending",
        )
        db.add(assessment)
        db.commit()

        with pytest.raises((ValueError, Retry, Exception)):
            run_quote_ai_analysis(
                quotation_id=99999,
                assessment_id=assessment.id,
            )


# ===========================================================================
# Test: Notifications fired from API endpoints (HTTP integration)
# ===========================================================================

class TestEndpointNotifications:
    """Verify that HTTP endpoints trigger the correct notifications."""

    @pytest.fixture(autouse=True)
    def setup_users(self, db, bank_user, architect_user, executive_user, supplier_user):
        """Ensure all users exist; cache tokens."""
        self.bank_token     = _login(bank_user.username)
        self.arch_token     = _login(architect_user.username)
        self.exec_token     = _login(executive_user.username)
        self.supplier_token = _login(supplier_user.username)

    def _auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_submit_baseline_triggers_notification(self, db, bank_user):
        """POST /baseline/{id}/submit should queue a BASELINE_SUBMITTED notification."""
        project = _make_project(db, bank_user.id, "Notif Submit Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Submit Notif Baseline",
            estimated_total_cost=1000000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            f"/api/v1/bank/baselines/{baseline.id}/submit",
            headers=self._auth(self.bank_token),
        )
        assert resp.status_code == 200

        sent = NotificationService.get_sent_for_event(NotificationEvent.BASELINE_SUBMITTED)
        # Should have one notification per architect/admin user
        assert len(sent) >= 1
        assert all(r.event == NotificationEvent.BASELINE_SUBMITTED for r in sent)

    def test_approve_technical_triggers_executive_notification(self, db, bank_user):
        """POST /baseline/{id}/approve at technical stage should notify executives."""
        project = _make_project(db, bank_user.id, "Notif Tech Approve Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Tech Approve Notif",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            f"/api/v1/bank/baselines/{baseline.id}/approve",
            json={"stage": "technical", "action": "approve", "comments": "All good"},
            headers=self._auth(self.arch_token),
        )
        assert resp.status_code == 200, resp.text

        sent = NotificationService.get_sent_for_event(
            NotificationEvent.BASELINE_APPROVED_TECHNICAL
        )
        assert len(sent) >= 1

    def test_approve_executive_triggers_owner_notification(self, db, bank_user):
        """POST /baseline/{id}/approve at executive stage should notify project owner."""
        project = _make_project(db, bank_user.id, "Notif Exec Approve Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Exec Approve Notif",
            approval_stage="executive",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            f"/api/v1/bank/baselines/{baseline.id}/approve",
            json={"stage": "executive", "action": "approve", "comments": "Approved"},
            headers=self._auth(self.exec_token),
        )
        assert resp.status_code == 200, resp.text

        sent = NotificationService.get_sent_for_event(
            NotificationEvent.BASELINE_APPROVED_FINAL
        )
        assert len(sent) >= 1
        # The notification should target the project owner
        assert any(r.recipient_email == bank_user.email for r in sent)

    def test_reject_baseline_triggers_owner_notification(self, db, bank_user):
        """POST /baseline/{id}/reject should notify the project owner."""
        project = _make_project(db, bank_user.id, "Notif Reject Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Reject Notif",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=500000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            f"/api/v1/bank/baselines/{baseline.id}/reject",
            json={"stage": "technical", "action": "reject", "reason": "Too expensive"},
            headers=self._auth(self.arch_token),
        )
        assert resp.status_code == 200, resp.text

        sent = NotificationService.get_sent_for_event(NotificationEvent.BASELINE_REJECTED)
        assert len(sent) >= 1
        assert any(r.recipient_email == bank_user.email for r in sent)
        assert any("Too expensive" in r.body_html for r in sent)

    def test_request_changes_triggers_owner_notification(self, db, bank_user):
        """POST /baseline/{id}/request-changes should notify the owner."""
        project = _make_project(db, bank_user.id, "Notif Changes Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Changes Notif",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=600000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            f"/api/v1/bank/baselines/{baseline.id}/request-changes",
            json={
                "stage": "technical",
                "action": "request_changes",
                "changes": "Need clearer hardware breakdown",
            },
            headers=self._auth(self.arch_token),
        )
        assert resp.status_code == 200, resp.text

        sent = NotificationService.get_sent_for_event(
            NotificationEvent.BASELINE_CHANGES_REQUESTED
        )
        assert len(sent) >= 1
        assert any("hardware breakdown" in r.body_html for r in sent)

    def test_publish_rfp_sends_invitations(self, db, bank_user, supplier_user):
        """POST /bank/rfp/publish should fire RFP_INVITATION_SENT for each supplier."""
        project = _make_project(db, bank_user.id, "Notif RFP Publish Test")
        baseline = ProjectBaseline(
            project_id=project.id,
            baseline_name="Approved",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=1000000,
            created_by=bank_user.id,
        )
        db.add(baseline)
        db.commit()

        resp = client.post(
            "/api/v1/bank/rfp/publish",
            json={
                "project_id": project.id,
                "deadline": "2026-09-01",
                "budget_visibility": "hidden",
                "supplier_ids": [supplier_user.id],
            },
            headers=self._auth(self.bank_token),
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["invitations_sent"] == 1

        sent = NotificationService.get_sent_for_event(NotificationEvent.RFP_INVITATION_SENT)
        assert len(sent) >= 1
        assert any(r.recipient_email == supplier_user.email for r in sent)
