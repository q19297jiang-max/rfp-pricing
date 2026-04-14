"""State Machine Service for Project Workflow.

This service manages state transitions for the complete bank-side workflow:
- Project states: DRAFT → ESTIMATION_IN_PROGRESS → BASELINE_PENDING_APPROVAL → BASELINE_APPROVED → RFP_PUBLISHED → VENDOR_SELECTED
- Baseline approval states: technical → executive → approved OR changes_requested
- RFP states: draft → published → closed
"""

from enum import Enum
from typing import Optional, List, Tuple, Literal
from sqlalchemy.orm import Session
from datetime import datetime, timezone

from ..models import Project, ProjectBaseline, User, RfpInvitation
from ..models.bank_side import ApprovalStageEnum, ApprovalStatusEnum
from ..models import ProjectStatusEnum


class ProjectState(str, Enum):
    """Project workflow states."""
    DRAFT = "draft"
    ESTIMATION_IN_PROGRESS = "estimation_in_progress"
    ESTIMATION_COMPLETED = "estimation_completed"
    BASELINE_PENDING_TECHNICAL = "baseline_pending_technical"
    BASELINE_PENDING_EXECUTIVE = "baseline_pending_executive"
    BASELINE_CHANGES_REQUESTED = "baseline_changes_requested"
    BASELINE_APPROVED = "baseline_approved"
    BASELINE_REJECTED = "baseline_rejected"
    RFP_DRAFT = "rfp_draft"
    RFP_PUBLISHED = "rfp_published"
    RFP_CLOSED = "rfp_closed"
    QUOTES_RECEIVED = "quotes_received"
    VENDOR_SELECTED = "vendor_selected"
    CONTRACT_PREPARATION = "contract_preparation"


class BaselineApprovalStage(str, Enum):
    """Baseline approval stages."""
    TECHNICAL = "technical"
    EXECUTIVE = "executive"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class StateTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""
    pass


class StateMachineService:
    """Service for managing project workflow state transitions."""

    # Valid state transitions
    PROJECT_TRANSITIONS = {
        ProjectState.DRAFT: [
            ProjectState.ESTIMATION_IN_PROGRESS,
            ProjectState.BASELINE_PENDING_TECHNICAL,  # Direct submission from draft
        ],
        ProjectState.ESTIMATION_IN_PROGRESS: [
            ProjectState.ESTIMATION_COMPLETED,
            ProjectState.BASELINE_PENDING_TECHNICAL,  # Submit without explicit 'completed' step
            ProjectState.DRAFT,  # Can cancel
        ],
        ProjectState.ESTIMATION_COMPLETED: [
            ProjectState.BASELINE_PENDING_TECHNICAL,
            ProjectState.ESTIMATION_IN_PROGRESS,  # Can revise
        ],
        ProjectState.BASELINE_PENDING_TECHNICAL: [
            ProjectState.BASELINE_PENDING_EXECUTIVE,
            ProjectState.BASELINE_CHANGES_REQUESTED,
            ProjectState.BASELINE_REJECTED,
        ],
        ProjectState.BASELINE_PENDING_EXECUTIVE: [
            ProjectState.BASELINE_APPROVED,
            ProjectState.BASELINE_CHANGES_REQUESTED,
            ProjectState.BASELINE_REJECTED,
        ],
        ProjectState.BASELINE_CHANGES_REQUESTED: [
            ProjectState.BASELINE_PENDING_TECHNICAL,  # Resubmit to technical
        ],
        ProjectState.BASELINE_APPROVED: [
            ProjectState.RFP_DRAFT,
            ProjectState.ESTIMATION_COMPLETED,  # Can create new baseline
        ],
        ProjectState.BASELINE_REJECTED: [
            ProjectState.ESTIMATION_IN_PROGRESS,  # Start over
        ],
        ProjectState.RFP_DRAFT: [
            ProjectState.RFP_PUBLISHED,
            ProjectState.BASELINE_APPROVED,  # Cancel
        ],
        ProjectState.RFP_PUBLISHED: [
            ProjectState.QUOTES_RECEIVED,
            ProjectState.RFP_CLOSED,
        ],
        ProjectState.QUOTES_RECEIVED: [
            ProjectState.VENDOR_SELECTED,
            ProjectState.RFP_CLOSED,
        ],
        ProjectState.VENDOR_SELECTED: [
            ProjectState.CONTRACT_PREPARATION,
        ],
    }

    @classmethod
    def get_project_state(cls, db: Session, project_id: int) -> ProjectState:
        """Determine the current state of a project based on its data."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Check for vendor selection
        if project.selected_vendor_id:
            return ProjectState.VENDOR_SELECTED

        # Check for received quotations
        if project.rfp_status == "published":
            # Check if any quotations have been received
            from ..models import Quotation
            quote_count = db.query(Quotation).filter(
                Quotation.project_id == project_id
            ).count()
            if quote_count > 0:
                return ProjectState.QUOTES_RECEIVED
            return ProjectState.RFP_PUBLISHED

        # Check baseline approval status (must come before rfp_status=="draft" check
        # because rfp_status defaults to "draft" on all new projects)
        latest_baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.project_id == project_id
        ).order_by(ProjectBaseline.created_at.desc()).first()

        if latest_baseline:
            if latest_baseline.approval_stage == "approved" or latest_baseline.approval_status == "approved":
                # Check if RFP draft was explicitly activated
                if project.workflow_state == ProjectState.RFP_DRAFT.value:
                    return ProjectState.RFP_DRAFT
                return ProjectState.BASELINE_APPROVED
            if latest_baseline.approval_stage == "rejected" or latest_baseline.approval_status == "rejected":
                return ProjectState.BASELINE_REJECTED
            if latest_baseline.approval_stage == "changes_requested" or latest_baseline.approval_status == "changes_requested":
                return ProjectState.BASELINE_CHANGES_REQUESTED
            if latest_baseline.approval_stage == "executive":
                return ProjectState.BASELINE_PENDING_EXECUTIVE
            if latest_baseline.approval_stage == "technical":
                return ProjectState.BASELINE_PENDING_TECHNICAL
            return ProjectState.ESTIMATION_COMPLETED

        # Fall back to stored workflow_state for non-derivable states
        # (e.g. ESTIMATION_IN_PROGRESS, ESTIMATION_COMPLETED before baseline creation)
        if project.workflow_state:
            try:
                return ProjectState(project.workflow_state)
            except ValueError:
                pass

        # Default to draft
        return ProjectState.DRAFT

    @classmethod
    def can_transition_to(cls, current_state: ProjectState, new_state: ProjectState) -> bool:
        """Check if a state transition is valid."""
        valid_transitions = cls.PROJECT_TRANSITIONS.get(current_state, [])
        return new_state in valid_transitions

    @classmethod
    def transition_project_state(
        cls,
        db: Session,
        project_id: int,
        new_state: ProjectState,
        user_id: Optional[int] = None,
        context: Optional[dict] = None
    ) -> Project:
        """Transition a project to a new state."""
        current_state = cls.get_project_state(db, project_id)

        # Idempotent: already in target state — nothing to do
        if current_state == new_state:
            project = db.query(Project).filter(Project.id == project_id).first()
            return project

        if not cls.can_transition_to(current_state, new_state):
            raise StateTransitionError(
                f"Cannot transition from {current_state} to {new_state}"
            )

        project = db.query(Project).filter(Project.id == project_id).first()

        # Persist the workflow state so non-derivable states survive round-trips
        project.workflow_state = new_state.value

        # Update project based on new state
        if new_state == ProjectState.ESTIMATION_IN_PROGRESS:
            pass  # workflow_state captures this
        elif new_state == ProjectState.ESTIMATION_COMPLETED:
            pass  # workflow_state captures this
        elif new_state == ProjectState.BASELINE_PENDING_TECHNICAL:
            pass  # Baseline data already set
        elif new_state == ProjectState.RFP_DRAFT:
            project.rfp_status = "draft"
        elif new_state == ProjectState.RFP_PUBLISHED:
            project.rfp_status = "published"
        elif new_state == ProjectState.QUOTES_RECEIVED:
            pass  # Status is determined by quotations
        elif new_state == ProjectState.VENDOR_SELECTED:
            if context and "vendor_id" in context:
                project.selected_vendor_id = context["vendor_id"]
                project.vendor_selection_date = datetime.now(timezone.utc)
            if context and "justification" in context:
                project.vendor_selection_justification = context["justification"]

        db.add(project)
        db.commit()
        db.refresh(project)

        return project

    @classmethod
    def submit_baseline_for_approval(
        cls,
        db: Session,
        baseline_id: int,
        user_id: int
    ) -> ProjectBaseline:
        """Submit a baseline for technical approval."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        # Check conflict of interest
        if baseline.created_by == user_id:
            # Get available architects
            architects = db.query(User).filter(
                User.role == "architect",
                User.is_active == True
            ).all()

            if not architects:
                # If no architects, allow admin to approve
                architects = db.query(User).filter(
                    User.role == "admin",
                    User.is_active == True
                ).all()

            if not architects:
                raise StateTransitionError(
                    "No technical approvers available. Please contact admin."
                )

        baseline.approval_stage = "technical"
        baseline.approval_status = "pending"
        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        # Update project state only when the project is in an early-enough state.
        # If the project is already RFP_PUBLISHED, QUOTES_RECEIVED, VENDOR_SELECTED,
        # or BASELINE_APPROVED (re-estimation after approval), the state machine
        # must not regress — just leave the project state alone.
        _states_that_allow_resubmit = {
            ProjectState.DRAFT,
            ProjectState.ESTIMATION_IN_PROGRESS,
            ProjectState.ESTIMATION_COMPLETED,
            ProjectState.BASELINE_CHANGES_REQUESTED,
            ProjectState.BASELINE_REJECTED,
        }
        try:
            current_state = cls.get_project_state(db, baseline.project_id)
            if current_state in _states_that_allow_resubmit:
                cls.transition_project_state(
                    db, baseline.project_id, ProjectState.BASELINE_PENDING_TECHNICAL
                )
            # For all other states (BASELINE_PENDING_TECHNICAL already, or downstream)
            # the baseline fields are already updated — no project-level transition needed.
        except StateTransitionError:
            # Transition not valid for current state — safe to ignore since the
            # baseline approval fields are already persisted above.
            pass

        return baseline

    @classmethod
    def approve_baseline(
        cls,
        db: Session,
        baseline_id: int,
        stage: Literal["technical", "executive"],
        approver_id: int,
        comments: Optional[str] = None
    ) -> ProjectBaseline:
        """Approve a baseline at the specified stage."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        # Check permissions
        approver = db.query(User).filter(User.id == approver_id).first()
        if not approver:
            raise ValueError(f"Approver {approver_id} not found")

        # Conflict of interest: creator cannot approve their own baseline
        # Exception: bank_admin is a full-workflow demo role — bypass COI check
        if baseline.created_by == approver_id and approver.role not in ["admin", "bank_admin"]:
            raise ValueError(
                f"User {approver_id} cannot approve their own baseline (conflict of interest)"
            )

        if stage == "technical":
            # Check if approver is architect or admin
            if approver.role not in ["architect", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only architects and admins can approve technical stage"
                )

            if baseline.approval_stage != "technical":
                raise StateTransitionError(
                    f"Cannot approve technical stage when baseline is in {baseline.approval_stage} stage"
                )

            # Update baseline
            baseline.technical_approver_id = approver_id
            baseline.technical_approval_date = datetime.now(timezone.utc)
            baseline.technical_comments = comments
            baseline.approval_stage = "executive"
            baseline.approval_status = "pending"

            # Update project state
            cls.transition_project_state(
                db, baseline.project_id, ProjectState.BASELINE_PENDING_EXECUTIVE
            )

        elif stage == "executive":
            # Check if approver is bank_executive or admin
            if approver.role not in ["bank_executive", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only bank executives and admins can approve executive stage"
                )

            if baseline.approval_stage != "executive":
                raise StateTransitionError(
                    f"Cannot approve executive stage when baseline is in {baseline.approval_stage} stage"
                )

            # Update baseline
            baseline.executive_approver_id = approver_id
            baseline.executive_approval_date = datetime.now(timezone.utc)
            baseline.executive_comments = comments
            baseline.approval_stage = "approved"
            baseline.approval_status = "approved"

            # Update project state
            cls.transition_project_state(
                db, baseline.project_id, ProjectState.BASELINE_APPROVED
            )

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        return baseline

    @classmethod
    def reject_baseline(
        cls,
        db: Session,
        baseline_id: int,
        stage: Literal["technical", "executive"],
        approver_id: int,
        reason: str
    ) -> ProjectBaseline:
        """Reject a baseline at the specified stage."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        approver = db.query(User).filter(User.id == approver_id).first()
        if not approver:
            raise ValueError(f"Approver {approver_id} not found")

        # Update baseline
        if stage == "technical":
            if approver.role not in ["architect", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only architects and admins can reject at technical stage"
                )
            if baseline.approval_stage != "technical":
                raise StateTransitionError(
                    f"Cannot reject technical stage when baseline is in {baseline.approval_stage} stage"
                )
            baseline.technical_comments = reason
        else:
            if approver.role not in ["bank_executive", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only bank executives and admins can reject at executive stage"
                )
            if baseline.approval_stage != "executive":
                raise StateTransitionError(
                    f"Cannot reject executive stage when baseline is in {baseline.approval_stage} stage"
                )
            baseline.executive_comments = reason

        baseline.approval_stage = "rejected"
        baseline.approval_status = "rejected"

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        # Update project state
        cls.transition_project_state(
            db, baseline.project_id, ProjectState.BASELINE_REJECTED
        )

        return baseline

    @classmethod
    def request_baseline_changes(
        cls,
        db: Session,
        baseline_id: int,
        stage: Literal["technical", "executive"],
        approver_id: int,
        changes: str
    ) -> ProjectBaseline:
        """Request changes for a baseline."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        approver = db.query(User).filter(User.id == approver_id).first()
        if not approver:
            raise ValueError(f"Approver {approver_id} not found")

        # Update baseline
        if stage == "technical":
            if approver.role not in ["architect", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only architects and admins can request changes at technical stage"
                )
            if baseline.approval_stage != "technical":
                raise StateTransitionError(
                    f"Cannot request technical-stage changes when baseline is in {baseline.approval_stage} stage"
                )
            baseline.technical_comments = changes
        else:
            if approver.role not in ["bank_executive", "admin", "bank_admin"]:
                raise StateTransitionError(
                    "Only bank executives and admins can request changes at executive stage"
                )
            if baseline.approval_stage != "executive":
                raise StateTransitionError(
                    f"Cannot request executive-stage changes when baseline is in {baseline.approval_stage} stage"
                )
            baseline.executive_comments = changes

        baseline.approval_stage = "changes_requested"
        baseline.approval_status = "changes_requested"
        baseline.change_request_details = changes

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        # Update project state
        cls.transition_project_state(
            db, baseline.project_id, ProjectState.BASELINE_CHANGES_REQUESTED
        )

        return baseline

    @classmethod
    def resubmit_baseline(
        cls,
        db: Session,
        baseline_id: int
    ) -> ProjectBaseline:
        """Resubmit a baseline after changes were requested."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            raise ValueError(f"Baseline {baseline_id} not found")

        if baseline.approval_stage != "changes_requested":
            raise ValueError(
                "Can only resubmit baselines that have changes requested"
            )

        # Reset to technical stage
        baseline.approval_stage = "technical"
        baseline.approval_status = "pending"
        baseline.change_request_details = None

        db.add(baseline)
        db.commit()
        db.refresh(baseline)

        cls.transition_project_state(
            db, baseline.project_id, ProjectState.BASELINE_PENDING_TECHNICAL
        )

        return baseline

    @classmethod
    def publish_rfp(
        cls,
        db: Session,
        project_id: int,
        supplier_ids: List[int],
        deadline: str,
        budget_visibility: str,
        user_id: int
    ) -> Project:
        """Publish an RFP to selected suppliers."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Check if project is approved
        approved_baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.project_id == project_id,
            ProjectBaseline.approval_stage == "approved"
        ).first()

        if not approved_baseline:
            raise ValueError(
                "Cannot publish RFP without an approved baseline"
            )

        # Create invitations
        for supplier_id in supplier_ids:
            invitation = RfpInvitation(
                project_id=project_id,
                supplier_id=supplier_id,
            )
            db.add(invitation)

        # Update project — parse ISO date string to datetime for SQLite compatibility
        from datetime import datetime as _dt
        project.rfp_deadline = _dt.fromisoformat(deadline) if isinstance(deadline, str) else deadline
        project.rfp_budget_visibility = budget_visibility
        project.rfp_status = "published"
        project.published_to_suppliers = True

        db.add(project)
        db.commit()
        db.refresh(project)

        return project

    @classmethod
    def select_vendor(
        cls,
        db: Session,
        project_id: int,
        quotation_id: int,
        vendor_id: int,
        justification: str,
        user_id: int
    ) -> Project:
        """Select a winning vendor for the project."""
        project = db.query(Project).filter(Project.id == project_id).first()
        if not project:
            raise ValueError(f"Project {project_id} not found")

        # Update project
        project.selected_vendor_id = vendor_id
        project.vendor_selection_date = datetime.now(timezone.utc)
        project.vendor_selection_justification = justification

        db.add(project)
        db.commit()
        db.refresh(project)

        return project

    @classmethod
    def check_conflict_of_interest(
        cls,
        db: Session,
        baseline_id: int,
        user_id: int
    ) -> bool:
        """Check if user has conflict of interest (created the baseline)."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == baseline_id
        ).first()

        if not baseline:
            return False

        return baseline.created_by == user_id

    @classmethod
    def get_available_approvers(
        cls,
        db: Session,
        stage: Literal["technical", "executive"],
        project_id: int
    ) -> List[User]:
        """Get available approvers for a given stage."""
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == project_id
        ).first()

        if not baseline:
            return []

        # Exclude the baseline creator
        exclude_user_id = baseline.created_by

        if stage == "technical":
            approvers = db.query(User).filter(
                User.role == "architect",
                User.is_active == True,
                User.id != exclude_user_id
            ).all()
        else:  # executive
            approvers = db.query(User).filter(
                User.role == "bank_executive",
                User.is_active == True,
                User.id != exclude_user_id
            ).all()

        return approvers
