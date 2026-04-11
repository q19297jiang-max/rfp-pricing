"""Tests for State Machine Service."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime
from app.services.state_machine_service import (
    StateMachineService,
    ProjectState,
    StateTransitionError,
)
from app.models import User, Project, ProjectBaseline
from app.core.database import Base


# ---------------------------------------------------------------------------
# Isolated in-memory SQLite engine so tests never touch the real database
# ---------------------------------------------------------------------------

TEST_DATABASE_URL = "sqlite:///:memory:"

_test_engine = create_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
)
_TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=_test_engine)


@pytest.fixture(autouse=True)
def _create_tables():
    """Create all tables before each test, drop them after."""
    Base.metadata.create_all(bind=_test_engine)
    yield
    Base.metadata.drop_all(bind=_test_engine)


@pytest.fixture
def db_session(_create_tables):
    """Provide an isolated in-memory DB session per test."""
    session = _TestSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_project(db_session):
    """Create a test project."""
    project = Project(
        name="Test Project",
        customer_name="Test Customer",
        rfp_pricing_model="managed_service",
        status="draft",
        owner_id=1,
    )
    db_session.add(project)
    db_session.commit()
    db_session.refresh(project)
    return project


@pytest.fixture
def admin_user(db_session):
    """Create an admin user."""
    user = User(
        username="admin",
        email="admin@test.com",
        hashed_password="hash",
        role="admin",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def architect_user(db_session):
    """Create an architect user."""
    user = User(
        username="architect",
        email="architect@test.com",
        hashed_password="hash",
        role="architect",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def executive_user(db_session):
    """Create an executive user."""
    user = User(
        username="executive",
        email="executive@test.com",
        hashed_password="hash",
        role="bank_executive",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


class TestProjectState:
    """Test project state management."""

    def test_get_initial_state(self, db_session, test_project):
        """Test that new projects start in DRAFT state."""
        state = StateMachineService.get_project_state(db_session, test_project.id)
        assert state == ProjectState.DRAFT

    def test_transition_from_draft_to_estimation(self, db_session, test_project):
        """Test DRAFT → ESTIMATION_IN_PROGRESS transition."""
        StateMachineService.transition_project_state(
            db_session,
            test_project.id,
            ProjectState.ESTIMATION_IN_PROGRESS,
        )

        state = StateMachineService.get_project_state(db_session, test_project.id)
        assert state == ProjectState.ESTIMATION_IN_PROGRESS

    def test_invalid_transition_raises_error(self, db_session, test_project):
        """Test that invalid transitions raise errors."""
        with pytest.raises(StateTransitionError):
            StateMachineService.transition_project_state(
                db_session,
                test_project.id,
                ProjectState.BASELINE_APPROVED,  # Can't jump from DRAFT
            )

    def test_can_transition_to_validates(self):
        """Test that can_transition_to correctly validates."""
        assert StateMachineService.can_transition_to(
            ProjectState.DRAFT,
            ProjectState.ESTIMATION_IN_PROGRESS
        )

        assert not StateMachineService.can_transition_to(
            ProjectState.DRAFT,
            ProjectState.BASELINE_APPROVED
        )

    def test_get_state_for_approved_baseline(self, db_session, test_project, admin_user):
        """Approved baselines should move the project to BASELINE_APPROVED."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Approved Baseline",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        state = StateMachineService.get_project_state(db_session, test_project.id)
        assert state == ProjectState.BASELINE_APPROVED

    def test_get_state_for_changes_requested_baseline(self, db_session, test_project, admin_user):
        """Change requests should move the project to BASELINE_CHANGES_REQUESTED."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Needs Changes",
            approval_stage="changes_requested",
            approval_status="changes_requested",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        state = StateMachineService.get_project_state(db_session, test_project.id)
        assert state == ProjectState.BASELINE_CHANGES_REQUESTED


class TestBaselineApproval:
    """Test baseline approval workflow."""

    def test_submit_baseline_for_approval(
        self, db_session, test_project, admin_user
    ):
        """Test submitting baseline for technical approval."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.submit_baseline_for_approval(
            db_session,
            baseline.id,
            admin_user.id,
        )

        assert result.approval_stage == "technical"
        assert result.approval_status == "pending"

    def test_approve_baseline_at_technical_stage(
        self, db_session, test_project, admin_user, architect_user
    ):
        """Test approving at technical stage moves to executive."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.approve_baseline(
            db_session,
            baseline.id,
            "technical",
            architect_user.id,
            comments="Approved",
        )

        assert result.approval_stage == "executive"
        assert result.technical_approver_id == architect_user.id
        assert result.approval_status == "pending"

    def test_approve_baseline_at_executive_stage(
        self, db_session, test_project, admin_user, executive_user
    ):
        """Test approving at executive stage completes approval."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="executive",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.approve_baseline(
            db_session,
            baseline.id,
            "executive",
            executive_user.id,
            comments="Approved",
        )

        assert result.approval_stage == "approved"
        assert result.approval_status == "approved"
        assert result.executive_approver_id == executive_user.id

    def test_reject_baseline_at_technical_stage(
        self, db_session, test_project, admin_user, architect_user
    ):
        """Test rejecting at technical stage."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.reject_baseline(
            db_session,
            baseline.id,
            "technical",
            architect_user.id,
            reason="Scope unclear",
        )

        assert result.approval_stage == "rejected"
        assert result.approval_status == "rejected"
        assert result.technical_comments == "Scope unclear"

    def test_request_changes_at_executive_stage(
        self, db_session, test_project, admin_user, executive_user
    ):
        """Test requesting changes at executive stage."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="executive",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.request_baseline_changes(
            db_session,
            baseline.id,
            "executive",
            executive_user.id,
            changes="Please reduce scope",
        )

        assert result.approval_stage == "changes_requested"
        assert result.approval_status == "changes_requested"
        assert result.executive_comments == "Please reduce scope"

    def test_reject_baseline_requires_matching_stage(
        self, db_session, test_project, admin_user, architect_user
    ):
        """Reject should fail when the requested stage does not match the baseline stage."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Executive Baseline",
            approval_stage="executive",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        with pytest.raises(StateTransitionError):
            StateMachineService.reject_baseline(
                db_session,
                baseline.id,
                "technical",
                architect_user.id,
                reason="Wrong stage",
            )

    def test_request_changes_requires_matching_stage(
        self, db_session, test_project, admin_user, executive_user
    ):
        """Request changes should fail when the requested stage does not match the baseline stage."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Technical Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        with pytest.raises(StateTransitionError):
            StateMachineService.request_baseline_changes(
                db_session,
                baseline.id,
                "executive",
                executive_user.id,
                changes="Wrong stage",
            )

    def test_non_architect_cannot_approve_technical(
        self, db_session, test_project, admin_user, executive_user
    ):
        """Test that only architects can approve technical stage."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        with pytest.raises(StateTransitionError):
            StateMachineService.approve_baseline(
                db_session,
                baseline.id,
                "technical",
                executive_user.id,  # Executive, not architect
                comments="Trying to approve",
            )

    def test_conflict_of_interest_prevention(
        self, db_session, test_project, admin_user
    ):
        """Test that users cannot approve their own baselines."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="technical",
            approval_status="pending",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        # Get available approvers should exclude the creator
        approvers = StateMachineService.get_available_approvers(
            db_session,
            "technical",
            baseline.id,
        )

        # Admin should not be in the list since they created the baseline
        assert admin_user.id not in [a.id for a in approvers]


class TestRFPWorkflow:
    """Test RFP publishing workflow."""

    def test_publish_rfp_requires_approved_baseline(
        self, db_session, test_project
    ):
        """Test that publishing requires an approved baseline."""
        with pytest.raises((StateTransitionError, ValueError)):
            StateMachineService.publish_rfp(
                db_session,
                test_project.id,
                [1, 2, 3],  # supplier_ids
                "2024-12-31",
                "hidden",
                1,
            )

    def test_publish_rfp_with_approved_baseline(
        self, db_session, test_project, admin_user
    ):
        """Test successful RFP publishing."""
        # Create and approve a baseline
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Test Baseline",
            approval_stage="approved",
            approval_status="approved",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.publish_rfp(
            db_session,
            test_project.id,
            [1, 2, 3],
            "2024-12-31",
            "hidden",
            admin_user.id,
        )

        assert result.rfp_status == "published"

    def test_select_vendor_updates_project(
        self, db_session, test_project, admin_user
    ):
        """Test selecting a vendor for the project."""
        result = StateMachineService.select_vendor(
            db_session,
            test_project.id,
            quotation_id=1,
            vendor_id=2,
            justification="Best value for money",
            user_id=admin_user.id,
        )

        assert result.selected_vendor_id == 2
        assert result.vendor_selection_justification == "Best value for money"

    def test_resubmit_baseline_moves_project_back_to_technical_review(
        self, db_session, test_project, admin_user
    ):
        """Resubmission should restore the project to technical review."""
        baseline = ProjectBaseline(
            project_id=test_project.id,
            baseline_name="Needs Revision",
            approval_stage="changes_requested",
            approval_status="changes_requested",
            change_request_details="Update the estimate",
            estimated_total_cost=1000000,
            created_by=admin_user.id,
        )
        db_session.add(baseline)
        db_session.commit()

        result = StateMachineService.resubmit_baseline(
            db_session,
            baseline.id,
        )

        db_session.refresh(test_project)
        state = StateMachineService.get_project_state(db_session, test_project.id)

        assert result.approval_stage == "technical"
        assert result.approval_status == "pending"
        assert result.change_request_details is None
        assert state == ProjectState.BASELINE_PENDING_TECHNICAL
