"""Bank-side API endpoints for RFP workflow management."""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from ...core.database import get_db
from ...core.auth import get_current_user
from ...models import User, Project, RoleEnum
from ...models.bank_side import RfpInvitation, RfpDocument, RfpDraft
from ...services.state_machine_service import StateMachineService, ProjectState
from ...services.notification_service import notification_service
from .deps import BANK_ROLES, VENDOR_ROLES, require_bank_role

logger = logging.getLogger(__name__)


def _fire(coro) -> None:
    """Fire-and-forget: schedule an async notification without blocking."""
    try:
        loop = asyncio.get_running_loop()
        asyncio.ensure_future(coro, loop=loop)
    except RuntimeError:
        try:
            asyncio.run(coro)
        except Exception as exc:
            logger.warning("Notification dispatch error: %s", exc)

router = APIRouter(prefix="/bank/rfp", tags=["bank-rfp"], dependencies=[Depends(require_bank_role)])


# ============================================
# Schemas
# ============================================

from pydantic import BaseModel, Field
from typing import Literal, Optional


class RfpPublishRequest(BaseModel):
    """Request to publish an RFP."""
    project_id: int
    deadline: str  # ISO date string
    budget_visibility: Literal["exact", "range", "hidden"] = "hidden"
    supplier_ids: List[int]
    questions_deadline: Optional[str] = None
    decision_date: Optional[str] = None
    cover_letter: Optional[str] = None
    requirements_summary: Optional[str] = None


class RfpInvitationCreate(BaseModel):
    """Create an RFP invitation."""
    project_id: int
    supplier_id: int
    message: Optional[str] = None


class RfpDocumentCreate(BaseModel):
    """Create an RFP document."""
    project_id: int
    document_id: int  # Reference to documents table
    is_required: bool = True
    description: Optional[str] = None


class RfpDraftCreate(BaseModel):
    """Create or update RFP draft."""
    project_id: int
    title: str
    cover_letter: Optional[str] = None
    requirements_summary: Optional[str] = None
    scope_of_work: Optional[str] = None
    technical_requirements: Optional[str] = None
    compliance_requirements: Optional[str] = None
    pricing_requirements: Optional[str] = None
    evaluation_criteria: Optional[str] = None
    timeline: Optional[str] = None
    terms_and_conditions: Optional[str] = None


class RfpDraftUpdate(BaseModel):
    """Update RFP draft fields."""
    title: Optional[str] = None
    cover_letter: Optional[str] = None
    requirements_summary: Optional[str] = None
    scope_of_work: Optional[str] = None
    technical_requirements: Optional[str] = None
    compliance_requirements: Optional[str] = None
    pricing_requirements: Optional[str] = None
    evaluation_criteria: Optional[str] = None
    timeline: Optional[str] = None
    terms_and_conditions: Optional[str] = None


# ============================================
# Endpoints
# ============================================

@router.post("/draft", response_model=dict)
def create_rfp_draft(
    request: RfpDraftCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create or update an RFP draft."""
    # Check if project exists
    project = db.query(Project).filter(Project.id == request.project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Check if draft exists
    draft = db.query(RfpDraft).filter(RfpDraft.project_id == request.project_id).first()

    if draft:
        # Update existing draft
        for field, value in request.model_dump(exclude_unset=True, exclude={"project_id"}).items():
            setattr(draft, field, value)
        draft.updated_at = datetime.utcnow()
    else:
        # Create new draft
        draft = RfpDraft(
            project_id=request.project_id,
            **{k: v for k, v in request.model_dump(exclude={"project_id"}).items()}
        )
        db.add(draft)

    db.commit()
    db.refresh(draft)

    return {
        "id": draft.id,
        "project_id": draft.project_id,
        "title": draft.title,
        "status": draft.status,
        "updated_at": draft.updated_at.isoformat() if draft.updated_at else None,
    }


@router.get("/draft/{project_id}", response_model=dict)
def get_rfp_draft(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get RFP draft for a project."""
    draft = db.query(RfpDraft).filter(RfpDraft.project_id == project_id).first()

    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")

    return {
        "id": draft.id,
        "project_id": draft.project_id,
        "title": draft.title,
        "cover_letter": draft.cover_letter,
        "requirements_summary": draft.requirements_summary,
        "scope_of_work": draft.scope_of_work,
        "technical_requirements": draft.technical_requirements,
        "compliance_requirements": draft.compliance_requirements,
        "pricing_requirements": draft.pricing_requirements,
        "evaluation_criteria": draft.evaluation_criteria,
        "timeline": draft.timeline,
        "terms_and_conditions": draft.terms_and_conditions,
        "status": draft.status,
        "created_at": draft.created_at.isoformat() if draft.created_at else None,
        "updated_at": draft.updated_at.isoformat() if draft.updated_at else None,
    }


@router.put("/draft/{project_id}", response_model=dict)
def update_rfp_draft(
    project_id: int,
    request: RfpDraftUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update RFP draft."""
    draft = db.query(RfpDraft).filter(RfpDraft.project_id == project_id).first()

    if not draft:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")

    # Update fields
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(draft, field, value)

    draft.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(draft)

    return {
        "id": draft.id,
        "project_id": draft.project_id,
        "updated_at": draft.updated_at.isoformat() if draft.updated_at else None,
    }


@router.post("/publish", response_model=dict)
def publish_rfp(
    request: RfpPublishRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Publish an RFP to selected suppliers.

    This creates invitations and updates the project status.
    """
    try:
        project = StateMachineService.publish_rfp(
            db=db,
            project_id=request.project_id,
            supplier_ids=request.supplier_ids,
            deadline=request.deadline,
            budget_visibility=request.budget_visibility,
            user_id=current_user.id
        )

        # Update additional RFP fields
        if request.questions_deadline:
            project.rfp_questions_deadline = datetime.fromisoformat(request.questions_deadline)
        if request.decision_date:
            project.rfp_decision_date = datetime.fromisoformat(request.decision_date)

        db.add(project)
        db.commit()
        db.refresh(project)

        # Notify each invited supplier
        for supplier_id in request.supplier_ids:
            supplier = db.query(User).filter(User.id == supplier_id).first()
            if supplier and supplier.email:
                _fire(notification_service.rfp_invitation_sent(
                    supplier_email=supplier.email,
                    supplier_name=supplier.username,
                    project_id=project.id,
                    project_name=project.name,
                    customer_name=project.customer_name,
                    project_type=getattr(project, "opportunity_type", "N/A") or "N/A",
                    rfp_deadline=project.rfp_deadline.strftime("%Y-%m-%d") if project.rfp_deadline else None,
                    questions_deadline=(
                        project.rfp_questions_deadline.strftime("%Y-%m-%d")
                        if project.rfp_questions_deadline else None
                    ),
                ))

        return {
            "project_id": project.id,
            "rfp_status": project.rfp_status,
            "rfp_deadline": project.rfp_deadline.isoformat() if project.rfp_deadline else None,
            "invitations_sent": len(request.supplier_ids),
        }

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/project/{project_id}/invitations", response_model=List[dict])
def get_rfp_invitations(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all RFP invitations for a project."""
    invitations = db.query(RfpInvitation).filter(
        RfpInvitation.project_id == project_id
    ).all()

    return [
        {
            "id": inv.id,
            "project_id": inv.project_id,
            "supplier_id": inv.supplier_id,
            "status": inv.status,
            "sent_at": inv.sent_at.isoformat() if inv.sent_at else None,
            "viewed_at": inv.viewed_at.isoformat() if inv.viewed_at else None,
            "responded_at": inv.responded_at.isoformat() if inv.responded_at else None,
        }
        for inv in invitations
    ]


@router.post("/invitations", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_invitation(
    request: RfpInvitationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create an RFP invitation for a supplier."""
    # Check for existing invitation
    existing = db.query(RfpInvitation).filter(
        RfpInvitation.project_id == request.project_id,
        RfpInvitation.supplier_id == request.supplier_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invitation already exists for this supplier"
        )

    invitation = RfpInvitation(
        project_id=request.project_id,
        supplier_id=request.supplier_id,
        message=request.message,
    )

    db.add(invitation)
    db.commit()
    db.refresh(invitation)

    return {
        "id": invitation.id,
        "project_id": invitation.project_id,
        "supplier_id": invitation.supplier_id,
        "status": invitation.status,
    }


@router.post("/invitations/{invitation_id}/send", response_model=dict)
def send_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Mark an invitation as sent."""
    invitation = db.query(RfpInvitation).filter(RfpInvitation.id == invitation_id).first()

    if not invitation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")

    invitation.status = "sent"
    invitation.sent_at = datetime.utcnow()

    db.commit()
    db.refresh(invitation)

    return {
        "id": invitation.id,
        "status": invitation.status,
        "sent_at": invitation.sent_at.isoformat() if invitation.sent_at else None,
    }


@router.get("/project/{project_id}/documents", response_model=List[dict])
def get_rfp_documents(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all RFP documents for a project."""
    documents = db.query(RfpDocument).filter(
        RfpDocument.project_id == project_id
    ).all()

    return [
        {
            "id": doc.id,
            "project_id": doc.project_id,
            "document_id": doc.document_id,
            "document_type": doc.document_type,
            "is_required": doc.is_required,
            "description": doc.description,
            "order": doc.order,
        }
        for doc in documents
    ]


@router.post("/documents", response_model=dict, status_code=status.HTTP_201_CREATED)
def add_rfp_document(
    request: RfpDocumentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Add a document to the RFP."""
    # Get current max order
    max_order = db.query(RfpDocument).filter(
        RfpDocument.project_id == request.project_id
    ).count()

    doc = RfpDocument(
        project_id=request.project_id,
        document_id=request.document_id,
        is_required=request.is_required,
        description=request.description,
        order=max_order + 1,
    )

    db.add(doc)
    db.commit()
    db.refresh(doc)

    return {
        "id": doc.id,
        "project_id": doc.project_id,
        "document_id": doc.document_id,
        "order": doc.order,
    }


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_rfp_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Remove a document from the RFP."""
    doc = db.query(RfpDocument).filter(RfpDocument.id == document_id).first()

    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    db.delete(doc)
    db.commit()


@router.get("/project/{project_id}/status", response_model=dict)
def get_rfp_project_status(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get RFP status and workflow state for a project."""
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Get current state from state machine
    current_state = StateMachineService.get_project_state(db, project_id)

    # Get invitations count
    invitations = db.query(RfpInvitation).filter(
        RfpInvitation.project_id == project_id
    ).all()

    return {
        "project_id": project.id,
        "rfp_status": project.rfp_status,
        "workflow_state": current_state,
        "rfp_deadline": project.rfp_deadline.isoformat() if project.rfp_deadline else None,
        "rfp_budget_visibility": project.rfp_budget_visibility,
        "invitations_sent": len([i for i in invitations if i.status == "sent"]),
        "invitations_pending": len([i for i in invitations if i.status == "pending"]),
        "invitations_accepted": len([i for i in invitations if i.status == "accepted"]),
        "invitations_declined": len([i for i in invitations if i.status == "declined"]),
    }


@router.post("/project/{project_id}/close", response_model=dict)
def close_rfp(
    project_id: int,
    reason: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Close an RFP without selecting a vendor."""
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    project.rfp_status = "closed"

    db.add(project)
    db.commit()
    db.refresh(project)

    return {
        "project_id": project.id,
        "rfp_status": project.rfp_status,
    }


# ============================================
# Vendor-project auto-create (called by vendor side)
# ============================================

@router.post("/project/{project_id}/vendor-project", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_vendor_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Auto-create a vendor-side project copy linked to a bank project.

    Called when a vendor accepts or starts working on an RFP invitation.
    Idempotent — returns the existing vendor project if one already exists
    for this (bank_project, vendor_user) pair.

    Accessible by: sales, architect, admin.
    """
    if current_user.role not in (VENDOR_ROLES | {RoleEnum.ADMIN}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vendor role required (sales, architect, or admin)",
        )

    bank_project = db.query(Project).filter(Project.id == project_id).first()
    if not bank_project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bank project not found")
    if bank_project.side != "bank":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Target project is not a bank project")

    # Idempotency check — reuse existing vendor project for this user
    existing = db.query(Project).filter(
        Project.rfp_project_id == project_id,
        Project.vendor_user_id == current_user.id,
        Project.side == "vendor",
    ).first()
    if existing:
        return {"vendor_project_id": existing.id, "created": False}

    # Verify the vendor has an invitation
    invitation = db.query(RfpInvitation).filter(
        RfpInvitation.project_id == project_id,
        RfpInvitation.supplier_id == current_user.id,
    ).first()
    if not invitation:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No RFP invitation found for this user and project",
        )

    # Mark invitation as accepted
    if invitation.status not in ("accepted", "responded"):
        invitation.status = "accepted"
        invitation.responded_at = datetime.utcnow()
        db.add(invitation)

    # Create the vendor project copy
    vendor_project = Project(
        name=bank_project.name,
        customer_name=bank_project.customer_name,
        region=bank_project.region,
        opportunity_type=bank_project.opportunity_type,
        rfp_pricing_model=bank_project.rfp_pricing_model,
        card_volume_forecast_5y=bank_project.card_volume_forecast_5y,
        card_volume_forecast_10y=bank_project.card_volume_forecast_10y,
        transaction_volume_forecast_5y=bank_project.transaction_volume_forecast_5y,
        transaction_volume_forecast_10y=bank_project.transaction_volume_forecast_10y,
        side="vendor",
        rfp_project_id=project_id,
        vendor_user_id=current_user.id,
        owner_id=current_user.id,
    )
    db.add(vendor_project)
    db.commit()
    db.refresh(vendor_project)

    return {"vendor_project_id": vendor_project.id, "created": True}
