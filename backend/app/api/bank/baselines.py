"""Bank-side API endpoints for baseline management."""

import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from typing import List, Literal, Optional

from ...core.database import get_db
from ...core.auth import get_current_user
from ...models import User, Project
from ...models.bank_side import ApprovalStageEnum, ProjectBaseline
from ...services.baseline_service import baseline_service
from ...services.state_machine_service import StateMachineService, StateTransitionError
from ...services.notification_service import NotificationService, notification_service
from .deps import require_bank_role

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Notification helpers (fire-and-forget in background)
# ---------------------------------------------------------------------------

def _fire(coro) -> None:
    """Schedule a coroutine as a fire-and-forget background task.

    Works whether or not an event loop is already running (FastAPI sync routes
    run in a thread pool, so we need to handle both cases).
    """
    try:
        loop = asyncio.get_running_loop()
        # There is a running loop — schedule as a background task
        asyncio.ensure_future(coro, loop=loop)
    except RuntimeError:
        # No running loop — run synchronously (test or non-async context)
        try:
            asyncio.run(coro)
        except Exception as exc:
            logger.warning("Notification dispatch error: %s", exc)


def _user_display(user: Optional[User]) -> str:
    return user.username if user else "Unknown"


def _user_email(user: Optional[User]) -> str:
    return user.email if user else ""


def _baseline_cost(baseline) -> float:
    try:
        return float(baseline.estimated_total_cost or 0)
    except (TypeError, ValueError):
        return 0.0

router = APIRouter(prefix="/bank/baselines", tags=["bank-baselines"], dependencies=[Depends(require_bank_role)])


# ============================================
# Schemas
# ============================================

class BaselineCreateRequest(BaseModel):
    project_id: int
    baseline_name: str
    description: Optional[str] = None
    estimation_data: Optional[dict] = None
    ai_prediction: Optional[dict] = None
    notes: Optional[str] = None
    submit_for_approval: bool = True


class BaselineUpdateRequest(BaseModel):
    baseline_name: Optional[str] = None
    description: Optional[str] = None
    estimation_data: Optional[dict] = None
    ai_prediction: Optional[dict] = None
    notes: Optional[str] = None


class ApprovalRequest(BaseModel):
    stage: Literal["technical", "executive"]
    action: Literal["approve", "reject", "request_changes"]
    comments: Optional[str] = None
    reason: Optional[str] = None  # For rejection
    changes: Optional[str] = None  # For change requests


# ============================================
# Endpoints
# ============================================

@router.post("/", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_baseline(
    request: BaselineCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new project baseline.

    Can be saved as draft or submitted for approval.
    """
    try:
        baseline = baseline_service.create_baseline(
            db=db,
            project_id=request.project_id,
            baseline_data=request.model_dump(),
            created_by=current_user.id
        )

        return {
            "id": baseline.id,
            "baseline_name": baseline.baseline_name,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
            "created_at": baseline.created_at.isoformat() if baseline.created_at else None,
        }
    except (ValueError, StateTransitionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/{baseline_id}", response_model=dict)
def get_baseline(
    baseline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a baseline by ID."""
    baseline = baseline_service.get_baseline(db, baseline_id)
    if not baseline:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Baseline not found")

    return {
        "id": baseline.id,
        "project_id": baseline.project_id,
        "baseline_name": baseline.baseline_name,
        "description": baseline.description,
        "estimation_data": baseline.estimation_data,
        "ai_prediction": baseline.ai_prediction,
        "estimated_total_cost": float(baseline.estimated_total_cost) if baseline.estimated_total_cost else None,
        "estimated_effort_hours": baseline.estimated_effort_hours,
        "estimated_duration_weeks": baseline.estimated_duration_weeks,
        "confidence_level": baseline.confidence_level,
        "methodology": baseline.methodology,
        "notes": baseline.notes,
        "approval_stage": baseline.approval_stage,
        "approval_status": baseline.approval_status,
        "created_by": baseline.created_by,
        "created_at": baseline.created_at.isoformat() if baseline.created_at else None,
        "technical_approver_id": baseline.technical_approver_id,
        "technical_approval_date": baseline.technical_approval_date.isoformat() if baseline.technical_approval_date else None,
        "technical_comments": baseline.technical_comments,
        "executive_approver_id": baseline.executive_approver_id,
        "executive_approval_date": baseline.executive_approval_date.isoformat() if baseline.executive_approval_date else None,
        "executive_comments": baseline.executive_comments,
        "change_request_details": baseline.change_request_details,
    }


@router.get("/project/{project_id}", response_model=List[dict])
def get_project_baselines(
    project_id: int,
    include_approved: bool = True,
    include_pending: bool = True,
    include_rejected: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all baselines for a project."""
    baselines = baseline_service.get_project_baselines(
        db=db,
        project_id=project_id,
        include_approved=include_approved,
        include_pending=include_pending,
        include_rejected=include_rejected,
    )

    return [
        {
            "id": b.id,
            "project_id": b.project_id,
            "baseline_name": b.baseline_name,
            "description": b.description,
            "estimated_total_cost": float(b.estimated_total_cost) if b.estimated_total_cost else None,
            "estimated_effort_hours": b.estimated_effort_hours,
            "estimated_duration_weeks": b.estimated_duration_weeks,
            "confidence_level": b.confidence_level,
            "approval_stage": b.approval_stage,
            "approval_status": b.approval_status,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in baselines
    ]


@router.put("/{baseline_id}", response_model=dict)
def update_baseline(
    baseline_id: int,
    request: BaselineUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a baseline (only for draft/changes_requested/rejected)."""
    try:
        baseline = baseline_service.update_baseline(
            db=db,
            baseline_id=baseline_id,
            update_data=request.model_dump(exclude_unset=True),
            updated_by=current_user.id
        )

        return {
            "id": baseline.id,
            "baseline_name": baseline.baseline_name,
            "approval_stage": baseline.approval_stage,
            "updated_at": baseline.updated_at.isoformat() if baseline.updated_at else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.delete("/{baseline_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_baseline(
    baseline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a baseline (only non-approved baselines)."""
    try:
        baseline_service.delete_baseline(db, baseline_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{baseline_id}/submit", response_model=dict)
def submit_baseline_for_approval(
    baseline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Submit a baseline for technical approval."""
    try:
        baseline = StateMachineService.submit_baseline_for_approval(
            db=db,
            baseline_id=baseline_id,
            user_id=current_user.id
        )

        # Notify all architects / admins who can perform technical review
        project = db.query(Project).filter(Project.id == baseline.project_id).first()
        reviewers = db.query(User).filter(
            User.role.in_(["architect", "admin"]),
            User.is_active == True,
        ).all()
        for reviewer in reviewers:
            if reviewer.email:
                _fire(notification_service.baseline_submitted(
                    approver_email=reviewer.email,
                    approver_name=_user_display(reviewer),
                    project_id=baseline.project_id,
                    project_name=project.name if project else f"Project {baseline.project_id}",
                    baseline_name=baseline.baseline_name or f"Baseline #{baseline.id}",
                    estimated_cost=_baseline_cost(baseline),
                    submitter_name=_user_display(current_user),
                ))

        return {
            "id": baseline.id,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
        }
    except (ValueError, StateTransitionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{baseline_id}/approve", response_model=dict)
def approve_baseline(
    baseline_id: int,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Approve a baseline at the specified stage."""
    if request.action != "approve":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /reject or /request_changes endpoints for other actions"
        )

    try:
        baseline = StateMachineService.approve_baseline(
            db=db,
            baseline_id=baseline_id,
            stage=request.stage,
            approver_id=current_user.id,
            comments=request.comments,
        )

        project = db.query(Project).filter(Project.id == baseline.project_id).first()
        project_name = project.name if project else f"Project {baseline.project_id}"
        baseline_name = baseline.baseline_name or f"Baseline #{baseline.id}"
        cost = _baseline_cost(baseline)

        if request.stage == "technical":
            # Technical approved → notify all executives for final approval
            executives = db.query(User).filter(
                User.role.in_(["bank_executive", "admin"]),
                User.is_active == True,
            ).all()
            for exec_user in executives:
                if exec_user.email:
                    _fire(notification_service.baseline_approved_technical(
                        executive_email=exec_user.email,
                        executive_name=_user_display(exec_user),
                        project_id=baseline.project_id,
                        project_name=project_name,
                        baseline_name=baseline_name,
                        estimated_cost=cost,
                        technical_approver_name=_user_display(current_user),
                        technical_comments=request.comments or "",
                    ))
        else:
            # Executive approved → notify project owner
            owner = db.query(User).filter(User.id == project.owner_id).first() if project else None
            if owner and owner.email:
                _fire(notification_service.baseline_approved_final(
                    owner_email=owner.email,
                    owner_name=_user_display(owner),
                    project_id=baseline.project_id,
                    project_name=project_name,
                    baseline_name=baseline_name,
                    estimated_cost=cost,
                    executive_approver_name=_user_display(current_user),
                ))

        return {
            "id": baseline.id,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{baseline_id}/reject", response_model=dict)
def reject_baseline(
    baseline_id: int,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Reject a baseline at the specified stage."""
    if request.action != "reject":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /approve or /request_changes endpoints for other actions"
        )

    try:
        baseline = StateMachineService.reject_baseline(
            db=db,
            baseline_id=baseline_id,
            stage=request.stage,
            approver_id=current_user.id,
            reason=request.reason or request.comments or "No reason provided",
        )

        project = db.query(Project).filter(Project.id == baseline.project_id).first()
        owner = db.query(User).filter(User.id == project.owner_id).first() if project else None
        if owner and owner.email:
            _fire(notification_service.baseline_rejected(
                owner_email=owner.email,
                owner_name=_user_display(owner),
                project_id=baseline.project_id,
                project_name=project.name if project else f"Project {baseline.project_id}",
                baseline_name=baseline.baseline_name or f"Baseline #{baseline.id}",
                stage=request.stage,
                rejector_name=_user_display(current_user),
                reason=request.reason or request.comments or "No reason provided",
            ))

        return {
            "id": baseline.id,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{baseline_id}/request-changes", response_model=dict)
def request_baseline_changes(
    baseline_id: int,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Request changes for a baseline at the specified stage."""
    if request.action != "request_changes":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use /approve or /reject endpoints for other actions"
        )

    try:
        baseline = StateMachineService.request_baseline_changes(
            db=db,
            baseline_id=baseline_id,
            stage=request.stage,
            approver_id=current_user.id,
            changes=request.changes or request.comments or "Please review and update",
        )

        project = db.query(Project).filter(Project.id == baseline.project_id).first()
        owner = db.query(User).filter(User.id == project.owner_id).first() if project else None
        if owner and owner.email:
            _fire(notification_service.baseline_changes_requested(
                owner_email=owner.email,
                owner_name=_user_display(owner),
                project_id=baseline.project_id,
                project_name=project.name if project else f"Project {baseline.project_id}",
                baseline_name=baseline.baseline_name or f"Baseline #{baseline.id}",
                stage=request.stage,
                reviewer_name=_user_display(current_user),
                change_details=request.changes or request.comments or "Please review and update",
            ))

        return {
            "id": baseline.id,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.post("/{baseline_id}/resubmit", response_model=dict)
def resubmit_baseline(
    baseline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Resubmit a baseline after changes were requested."""
    try:
        baseline = StateMachineService.resubmit_baseline(db=db, baseline_id=baseline_id)

        project = db.query(Project).filter(Project.id == baseline.project_id).first()
        reviewers = db.query(User).filter(
            User.role.in_(["architect", "admin"]),
            User.is_active == True,
        ).all()
        for reviewer in reviewers:
            if reviewer.email:
                _fire(notification_service.baseline_resubmitted(
                    approver_email=reviewer.email,
                    approver_name=_user_display(reviewer),
                    project_id=baseline.project_id,
                    project_name=project.name if project else f"Project {baseline.project_id}",
                    baseline_name=baseline.baseline_name or f"Baseline #{baseline.id}",
                    estimated_cost=_baseline_cost(baseline),
                    submitter_name=_user_display(current_user),
                ))

        return {
            "id": baseline.id,
            "approval_stage": baseline.approval_stage,
            "approval_status": baseline.approval_status,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/pending/{stage}", response_model=List[dict])
def get_pending_approvals(
    stage: Literal["technical", "executive"],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get baselines pending approval at the specified stage."""
    baselines = baseline_service.get_pending_approvals(
        db=db,
        stage=stage,
        user_id=current_user.id
    )

    return [
        {
            "id": b.id,
            "project_id": b.project_id,
            "baseline_name": b.baseline_name,
            "description": b.description,
            "estimated_total_cost": float(b.estimated_total_cost) if b.estimated_total_cost else None,
            "created_by": b.created_by,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in baselines
    ]


@router.get("/{baseline_id}/history", response_model=dict)
def get_approval_history(
    baseline_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get approval history for a baseline."""
    try:
        return baseline_service.get_approval_history(db=db, baseline_id=baseline_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


class CompareBaselinesRequest(BaseModel):
    baseline_ids: List[int] = Field(..., min_length=2, description="IDs of at least 2 baselines to compare")


@router.post("/compare", response_model=List[dict])
def compare_baselines(
    request: CompareBaselinesRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare multiple baselines."""
    if len(request.baseline_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least 2 baseline IDs to compare"
        )

    return baseline_service.compare_baselines(db=db, baseline_ids=request.baseline_ids)


class SetCurrentBaselineRequest(BaseModel):
    baseline_id: int = Field(..., description="ID of the baseline to set as current")


@router.post("/project/{project_id}/set-current", response_model=dict)
def set_current_baseline(
    project_id: int,
    request: SetCurrentBaselineRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Set a baseline as the current baseline for a project."""
    try:
        project = baseline_service.set_current_baseline(
            db=db,
            project_id=project_id,
            baseline_id=request.baseline_id,
            user_id=current_user.id
        )

        return {
            "project_id": project.id,
            "current_baseline_id": project.current_baseline_id,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
