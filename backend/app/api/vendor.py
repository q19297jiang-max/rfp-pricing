"""Vendor-side API endpoints for RFP invitation and bidding workflow."""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .bank.deps import VENDOR_ROLES
from ..core.auth import get_current_user
from ..core.database import get_db
from ..models import Project, RoleEnum, User
from ..models.bank_side import RfpDraft, RfpInvitation

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/vendor", tags=["vendor"])

# ------------------------------------------------------------
# Role guards
# ------------------------------------------------------------

_VENDOR_AND_ADMIN = VENDOR_ROLES | frozenset({RoleEnum.ADMIN})


def require_vendor_role(current_user: User = Depends(get_current_user)) -> User:
    """FastAPI dependency: restrict endpoint to vendor-side roles (sales, architect, admin)."""
    if current_user.role not in _VENDOR_AND_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Vendor role required (sales, architect, or admin)",
        )
    return current_user


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------

def _generate_vendor_project_code(db: Session, customer_name: str) -> str:
    """Generate a unique vendor project code in the format VND-{ABBR}-{YEAR}-{NNN}."""
    current_year = datetime.utcnow().year
    # Derive abbreviation from customer name (initials for multi-word, first 5 chars otherwise)
    cleaned = re.sub(r'[^A-Za-z0-9]', '', customer_name).upper()
    words = customer_name.split()
    if len(words) > 1:
        abbr = ''.join(w[0].upper() for w in words if w)
        abbr = abbr[:5] if len(abbr) >= 3 else cleaned[:5]
    else:
        abbr = cleaned[:5] if len(cleaned) >= 3 else (cleaned + 'XXX')[:3]

    pattern = f"VND-{abbr}-{current_year}-%"
    last = (
        db.query(Project)
        .filter(Project.project_code.like(pattern))
        .order_by(Project.project_code.desc())
        .first()
    )
    if last and last.project_code:
        parts = last.project_code.split('-')
        next_seq = int(parts[-1]) + 1 if len(parts) == 4 and parts[-1].isdigit() else 1
    else:
        next_seq = 1
    return f"VND-{abbr}-{current_year}-{next_seq:03d}"


def _invitation_to_dict(inv: RfpInvitation, bank_project: Optional[Project] = None) -> Dict[str, Any]:
    d: Dict[str, Any] = {
        "id": inv.id,
        "project_id": inv.project_id,
        "supplier_id": inv.supplier_id,
        "status": inv.status,
        "message": inv.message,
        "sent_at": inv.sent_at.isoformat() if inv.sent_at else None,
        "viewed_at": inv.viewed_at.isoformat() if inv.viewed_at else None,
        "responded_at": inv.responded_at.isoformat() if inv.responded_at else None,
        "created_at": inv.created_at.isoformat() if inv.created_at else None,
    }
    if bank_project:
        d["bank_project"] = {
            "id": bank_project.id,
            "project_code": bank_project.project_code,
            "name": bank_project.name,
            "customer_name": bank_project.customer_name,
            "region": bank_project.region,
            "rfp_deadline": bank_project.rfp_deadline.isoformat() if bank_project.rfp_deadline else None,
            "rfp_status": bank_project.rfp_status,
            "card_volume_forecast_5y": float(bank_project.card_volume_forecast_5y or 0),
            "transaction_volume_forecast_5y": float(bank_project.transaction_volume_forecast_5y or 0),
        }
    return d


# ------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------

@router.get("/invitations", response_model=List[dict])
def list_invitations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """List all RFP invitations for the current vendor user."""
    invitations = (
        db.query(RfpInvitation)
        .filter(RfpInvitation.supplier_id == current_user.id)
        .order_by(RfpInvitation.created_at.desc())
        .all()
    )

    result = []
    for inv in invitations:
        bank_project = db.query(Project).filter(Project.id == inv.project_id).first()
        result.append(_invitation_to_dict(inv, bank_project))
    return result


@router.get("/invitations/{invitation_id}", response_model=dict)
def get_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """Get a single RFP invitation with full bank project and RFP draft details."""
    inv = (
        db.query(RfpInvitation)
        .filter(
            RfpInvitation.id == invitation_id,
            RfpInvitation.supplier_id == current_user.id,
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")

    # Mark as viewed if still pending/sent
    if inv.status in ("pending", "sent"):
        inv.status = "viewed"
        inv.viewed_at = inv.viewed_at or datetime.utcnow()
        db.add(inv)
        db.commit()
        db.refresh(inv)

    bank_project = db.query(Project).filter(Project.id == inv.project_id).first()
    rfp_draft = db.query(RfpDraft).filter(RfpDraft.project_id == inv.project_id).first()

    # Check if vendor already has a project for this RFP
    vendor_project = (
        db.query(Project)
        .filter(
            Project.rfp_project_id == inv.project_id,
            Project.vendor_user_id == current_user.id,
            Project.side == "vendor",
        )
        .first()
    )

    result = _invitation_to_dict(inv, bank_project)
    result["rfp_draft"] = None
    if rfp_draft:
        result["rfp_draft"] = {
            "title": rfp_draft.title,
            "cover_letter": rfp_draft.cover_letter,
            "requirements_summary": rfp_draft.requirements_summary,
            "scope_of_work": rfp_draft.scope_of_work,
            "technical_requirements": rfp_draft.technical_requirements,
            "compliance_requirements": rfp_draft.compliance_requirements,
            "pricing_requirements": rfp_draft.pricing_requirements,
            "evaluation_criteria": rfp_draft.evaluation_criteria,
            "timeline": rfp_draft.timeline,
            "terms_and_conditions": rfp_draft.terms_and_conditions,
        }
    result["vendor_project_id"] = vendor_project.id if vendor_project else None
    return result


@router.post("/invitations/{invitation_id}/accept", response_model=dict)
def accept_invitation(
    invitation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """Accept an RFP invitation and auto-create a vendor project copy.

    Idempotent — returns the existing vendor project if already created.
    """
    inv = (
        db.query(RfpInvitation)
        .filter(
            RfpInvitation.id == invitation_id,
            RfpInvitation.supplier_id == current_user.id,
        )
        .first()
    )
    if not inv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found")

    bank_project = db.query(Project).filter(Project.id == inv.project_id).first()
    if not bank_project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bank project not found")

    # Idempotency check
    existing = (
        db.query(Project)
        .filter(
            Project.rfp_project_id == inv.project_id,
            Project.vendor_user_id == current_user.id,
            Project.side == "vendor",
        )
        .first()
    )
    if existing:
        return {
            "vendor_project_id": existing.id,
            "invitation_status": inv.status,
            "created": False,
        }

    # Mark invitation accepted
    if inv.status not in ("accepted", "responded"):
        inv.status = "accepted"
        inv.responded_at = inv.responded_at or datetime.utcnow()
        db.add(inv)

    # Create vendor project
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
        project_code=_generate_vendor_project_code(db, bank_project.customer_name),
        side="vendor",
        rfp_project_id=bank_project.id,
        vendor_user_id=current_user.id,
        owner_id=current_user.id,
    )
    db.add(vendor_project)
    db.commit()
    db.refresh(vendor_project)

    return {
        "vendor_project_id": vendor_project.id,
        "invitation_status": inv.status,
        "created": True,
    }


@router.get("/projects", response_model=List[dict])
def list_vendor_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """List all vendor-side projects owned by the current user."""
    projects = (
        db.query(Project)
        .filter(
            Project.side == "vendor",
            Project.vendor_user_id == current_user.id,
        )
        .order_by(Project.created_at.desc())
        .all()
    )

    result = []
    for p in projects:
        result.append({
            "id": p.id,
            "project_code": p.project_code,
            "name": p.name,
            "customer_name": p.customer_name,
            "region": p.region,
            "opportunity_type": p.opportunity_type,
            "rfp_pricing_model": p.rfp_pricing_model or "managed_service",
            "card_volume_forecast_5y": p.card_volume_forecast_5y or 0,
            "card_volume_forecast_10y": p.card_volume_forecast_10y or 0,
            "transaction_volume_forecast_5y": p.transaction_volume_forecast_5y or 0,
            "transaction_volume_forecast_10y": p.transaction_volume_forecast_10y or 0,
            "status": p.status.value if p.status else "draft",
            "owner_id": p.owner_id,
            "side": p.side,
            "rfp_project_id": p.rfp_project_id,
            "vendor_user_id": p.vendor_user_id,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "updated_at": p.updated_at.isoformat() if p.updated_at else None,
        })
    return result


@router.get("/projects/{project_id}", response_model=dict)
def get_vendor_project(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """Get a single vendor-side project owned by the current user."""
    project = (
        db.query(Project)
        .filter(
            Project.id == project_id,
            Project.side == "vendor",
            Project.vendor_user_id == current_user.id,
        )
        .first()
    )
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    return {
        "id": project.id,
        "project_code": project.project_code,
        "name": project.name,
        "customer_name": project.customer_name,
        "region": project.region,
        "opportunity_type": project.opportunity_type,
        "rfp_pricing_model": project.rfp_pricing_model or "managed_service",
        "card_volume_forecast_5y": float(project.card_volume_forecast_5y or 0),
        "card_volume_forecast_10y": float(project.card_volume_forecast_10y or 0),
        "transaction_volume_forecast_5y": float(project.transaction_volume_forecast_5y or 0),
        "transaction_volume_forecast_10y": float(project.transaction_volume_forecast_10y or 0),
        "status": project.status.value if project.status else "draft",
        "owner_id": project.owner_id,
        "side": project.side,
        "rfp_project_id": project.rfp_project_id,
        "vendor_user_id": project.vendor_user_id,
        "created_at": project.created_at.isoformat() if project.created_at else None,
        "updated_at": project.updated_at.isoformat() if project.updated_at else None,
    }


@router.get("/bid-status", response_model=dict)
def get_bid_status(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_vendor_role),
):
    """Get bid pipeline summary for the current vendor user."""
    # Count invitations by status
    invitations = (
        db.query(RfpInvitation)
        .filter(RfpInvitation.supplier_id == current_user.id)
        .all()
    )
    open_invitations = len([i for i in invitations if i.status in ("pending", "sent", "viewed")])
    accepted_invitations = len([i for i in invitations if i.status == "accepted"])
    declined_invitations = len([i for i in invitations if i.status == "declined"])

    # Count vendor projects by status
    vendor_projects = (
        db.query(Project)
        .filter(
            Project.side == "vendor",
            Project.vendor_user_id == current_user.id,
        )
        .all()
    )
    draft_projects = len([p for p in vendor_projects if str(p.status).lower() in ("draft", "projectstatusenum.draft")])
    submitted_projects = len([p for p in vendor_projects if str(p.status).lower() in ("submitted", "projectstatusenum.submitted")])
    won_projects = len([p for p in vendor_projects if str(p.status).lower() in ("won", "projectstatusenum.won")])
    lost_projects = len([p for p in vendor_projects if str(p.status).lower() in ("lost", "projectstatusenum.lost")])

    return {
        "invitations": {
            "open": open_invitations,
            "accepted": accepted_invitations,
            "declined": declined_invitations,
            "total": len(invitations),
        },
        "bids": {
            "draft": draft_projects,
            "submitted": submitted_projects,
            "won": won_projects,
            "lost": lost_projects,
            "total": len(vendor_projects),
        },
    }
