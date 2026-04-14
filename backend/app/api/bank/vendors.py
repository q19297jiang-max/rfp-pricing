"""Bank-side API endpoints for vendor comparison and selection."""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime

from ...core.database import get_db
from ...core.auth import get_current_user
from ...models import User, Project, Quotation
from ...models.bank_side import VendorProposalAssessment
from ...services.state_machine_service import StateMachineService
from ...services.notification_service import notification_service
from .deps import require_bank_role

logger = logging.getLogger(__name__)


def _fire(coro) -> None:
    """Fire-and-forget: schedule an async notification without blocking."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(coro)
        else:
            loop.run_until_complete(coro)
    except Exception as exc:
        logger.warning("Notification dispatch error: %s", exc)

router = APIRouter(prefix="/bank/vendors", tags=["bank-vendors"], dependencies=[Depends(require_bank_role)])


# ============================================
# Schemas
# ============================================

from pydantic import BaseModel, Field
from typing import Optional


class VendorAssessmentCreate(BaseModel):
    """Create a vendor proposal assessment."""
    quotation_id: int
    technical_score: Optional[int] = Field(None, ge=0, le=100)
    commercial_score: Optional[int] = Field(None, ge=0, le=100)
    risk_score: Optional[int] = Field(None, ge=0, le=100)
    overall_score: Optional[int] = Field(None, ge=0, le=100)
    strengths: Optional[List[str]] = None
    weaknesses: Optional[List[str]] = None
    risks: Optional[List[str]] = None
    recommendations: Optional[str] = None
    notes: Optional[str] = None


class VendorAssessmentUpdate(BaseModel):
    """Update vendor assessment."""
    technical_score: Optional[int] = Field(None, ge=0, le=100)
    commercial_score: Optional[int] = Field(None, ge=0, le=100)
    risk_score: Optional[int] = Field(None, ge=0, le=100)
    overall_score: Optional[int] = Field(None, ge=0, le=100)
    strengths: Optional[List[str]] = None
    weaknesses: Optional[List[str]] = None
    risks: Optional[List[str]] = None
    recommendations: Optional[str] = None
    notes: Optional[str] = None


class VendorSelectionRequest(BaseModel):
    """Select a vendor for the project."""
    project_id: int
    quotation_id: int
    vendor_id: int
    justification: str


class ComparisonRequest(BaseModel):
    """Compare vendor quotations."""
    project_id: int
    quotation_ids: List[int]


# ============================================
# Endpoints
# ============================================

@router.get("/project/{project_id}/quotations", response_model=List[dict])
def get_project_quotations(
    project_id: int,
    include_assessments: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all quotations for a project (vendor proposals)."""
    quotations = db.query(Quotation).filter(
        Quotation.project_id == project_id
    ).order_by(Quotation.total_price).all()

    result = []
    for quote in quotations:
        quote_data = {
            "id": quote.id,
            "quotation_code": quote.quotation_code,
            "project_id": quote.project_id,
            "version_number": quote.version_number,
            "total_price": float(quote.total_price) if quote.total_price else 0,
            "currency": quote.currency,
            "status": quote.status.value if hasattr(quote.status, 'value') else quote.status,
            "created_at": quote.created_at.isoformat() if quote.created_at else None,
            "created_by": quote.created_by,
        }

        if include_assessments:
            assessment = db.query(VendorProposalAssessment).filter(
                VendorProposalAssessment.quotation_id == quote.id
            ).first()

            if assessment:
                quote_data["assessment"] = {
                    "id": assessment.id,
                    "technical_score": assessment.technical_score,
                    "commercial_score": assessment.commercial_score,
                    "risk_score": assessment.risk_score,
                    "overall_score": assessment.overall_score,
                    "rank_position": assessment.rank_position,
                }
            else:
                quote_data["assessment"] = None

        result.append(quote_data)

    return result


@router.get("/quotation/{quotation_id}/details", response_model=dict)
def get_quotation_details(
    quotation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get detailed quotation information including line items."""
    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()

    if not quotation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")

    # Get line items
    line_items = []
    for item in quotation.line_items:
        line_items.append({
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "quantity": float(item.quantity) if item.quantity else 0,
            "unit_price": float(item.unit_price) if item.unit_price else 0,
            "line_total": float(item.line_total) if item.line_total else 0,
            "category": item.category,
            "cost_type": item.cost_type.value if hasattr(item.cost_type, 'value') else item.cost_type,
            "sku": item.sku,
        })

    return {
        "id": quotation.id,
        "quotation_code": quotation.quotation_code,
        "project_id": quotation.project_id,
        "total_price": float(quotation.total_price) if quotation.total_price else 0,
        "currency": quotation.currency,
        "status": quotation.status.value if hasattr(quotation.status, 'value') else quotation.status,
        "created_at": quotation.created_at.isoformat() if quotation.created_at else None,
        "created_by": quotation.created_by,
        "line_items": line_items,
        "subtotal": float(quotation.subtotal) if quotation.subtotal else 0,
        "discount_percentage": float(quotation.discount_percentage) if quotation.discount_percentage else 0,
        "margin_percentage": float(quotation.margin_percentage) if quotation.margin_percentage else 0,
        "gross_margin": float(quotation.gross_margin) if quotation.gross_margin else 0,
    }


@router.post("/assessments", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_assessment(
    request: VendorAssessmentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a vendor proposal assessment."""
    # Check quotation exists
    quotation = db.query(Quotation).filter(Quotation.id == request.quotation_id).first()
    if not quotation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")

    # Check if assessment exists
    existing = db.query(VendorProposalAssessment).filter(
        VendorProposalAssessment.quotation_id == request.quotation_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Assessment already exists for this quotation"
        )

    # Create assessment
    assessment = VendorProposalAssessment(
        quotation_id=request.quotation_id,
        technical_score=request.technical_score,
        commercial_score=request.commercial_score,
        risk_score=request.risk_score,
        overall_score=request.overall_score,
        strengths=request.strengths,
        weaknesses=request.weaknesses,
        risks=request.risks,
        recommendations=request.recommendations,
        notes=request.notes,
        assessed_by=current_user.id,
    )

    db.add(assessment)
    db.commit()
    db.refresh(assessment)

    # Update quotation with assessment reference
    quotation.vendor_assessment_id = assessment.id
    db.add(quotation)
    db.commit()

    return {
        "id": assessment.id,
        "quotation_id": assessment.quotation_id,
        "overall_score": assessment.overall_score,
        "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
    }


@router.get("/assessments/{assessment_id}", response_model=dict)
def get_assessment(
    assessment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get a vendor assessment by ID."""
    assessment = db.query(VendorProposalAssessment).filter(
        VendorProposalAssessment.id == assessment_id
    ).first()

    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")

    return {
        "id": assessment.id,
        "quotation_id": assessment.quotation_id,
        "technical_score": assessment.technical_score,
        "commercial_score": assessment.commercial_score,
        "risk_score": assessment.risk_score,
        "overall_score": assessment.overall_score,
        "strengths": assessment.strengths,
        "weaknesses": assessment.weaknesses,
        "risks": assessment.risks,
        "recommendations": assessment.recommendations,
        "notes": assessment.notes,
        "rank_position": assessment.rank_position,
        "assessed_by": assessment.assessed_by,
        "created_at": assessment.created_at.isoformat() if assessment.created_at else None,
        "updated_at": assessment.updated_at.isoformat() if assessment.updated_at else None,
    }


@router.put("/assessments/{assessment_id}", response_model=dict)
def update_assessment(
    assessment_id: int,
    request: VendorAssessmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Update a vendor assessment."""
    assessment = db.query(VendorProposalAssessment).filter(
        VendorProposalAssessment.id == assessment_id
    ).first()

    if not assessment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")

    # Update fields
    for field, value in request.model_dump(exclude_unset=True).items():
        setattr(assessment, field, value)

    assessment.updated_at = datetime.utcnow()

    db.add(assessment)
    db.commit()
    db.refresh(assessment)

    return {
        "id": assessment.id,
        "quotation_id": assessment.quotation_id,
        "updated_at": assessment.updated_at.isoformat() if assessment.updated_at else None,
    }


@router.post("/compare", response_model=List[dict])
def compare_quotations(
    request: ComparisonRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare multiple quotations side by side."""
    if len(request.quotation_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least 2 quotations to compare"
        )

    quotations = db.query(Quotation).filter(
        Quotation.id.in_(request.quotation_ids),
        Quotation.project_id == request.project_id
    ).all()

    result = []
    for quote in quotations:
        # Get assessment
        assessment = db.query(VendorProposalAssessment).filter(
            VendorProposalAssessment.quotation_id == quote.id
        ).first()

        quote_data = {
            "id": quote.id,
            "quotation_code": quote.quotation_code,
            "total_price": float(quote.total_price) if quote.total_price else 0,
            "subtotal": float(quote.subtotal) if quote.subtotal else 0,
            "margin_percentage": float(quote.margin_percentage) if quote.margin_percentage else 0,
            "gross_margin": float(quote.gross_margin) if quote.gross_margin else 0,
            "currency": quote.currency,
            "version_number": quote.version_number,
        }

        if assessment:
            quote_data["assessment"] = {
                "technical_score": assessment.technical_score,
                "commercial_score": assessment.commercial_score,
                "risk_score": assessment.risk_score,
                "overall_score": assessment.overall_score,
                "rank_position": assessment.rank_position,
            }

        result.append(quote_data)

    return result


@router.post("/rank-vendors", response_model=dict)
def rank_vendors(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Rank vendors by overall assessment score.

    Updates rank_position for all assessments in the project.
    """
    # Get all assessments for the project with valid scores
    assessments = db.query(VendorProposalAssessment).join(
        Quotation, VendorProposalAssessment.quotation_id == Quotation.id
    ).filter(
        Quotation.project_id == project_id,
        VendorProposalAssessment.overall_score.isnot(None)
    ).order_by(VendorProposalAssessment.overall_score.desc()).all()

    for idx, assessment in enumerate(assessments, 1):
        assessment.rank_position = idx

    db.commit()

    return {
        "project_id": project_id,
        "vendors_ranked": len(assessments),
    }


@router.post("/select-vendor", response_model=dict)
def select_vendor(
    request: VendorSelectionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Select a winning vendor for the project."""
    try:
        project = StateMachineService.select_vendor(
            db=db,
            project_id=request.project_id,
            quotation_id=request.quotation_id,
            vendor_id=request.vendor_id,
            justification=request.justification,
            user_id=current_user.id
        )

        # Notify the winning vendor
        winner = db.query(User).filter(User.id == request.vendor_id).first()
        if winner and winner.email:
            _fire(notification_service.vendor_selected(
                vendor_email=winner.email,
                vendor_name=winner.username,
                project_id=project.id,
                project_name=project.name,
                justification=request.justification,
            ))

        # Notify non-selected vendors who submitted quotations
        all_quotations = db.query(Quotation).filter(
            Quotation.project_id == request.project_id
        ).all()
        notified_ids = {request.vendor_id}
        for q in all_quotations:
            vendor_id = q.created_by
            if vendor_id and vendor_id not in notified_ids:
                vendor = db.query(User).filter(User.id == vendor_id).first()
                if vendor and vendor.email:
                    _fire(notification_service.vendor_not_selected(
                        vendor_email=vendor.email,
                        vendor_name=vendor.username,
                        project_id=project.id,
                        project_name=project.name,
                    ))
                notified_ids.add(vendor_id)

        return {
            "project_id": project.id,
            "selected_vendor_id": project.selected_vendor_id,
            "vendor_selection_date": project.vendor_selection_date.isoformat() if project.vendor_selection_date else None,
        }

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.get("/project/{project_id}/selected-vendor", response_model=dict)
def get_selected_vendor(
    project_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get the selected vendor for a project."""
    project = db.query(Project).filter(Project.id == project_id).first()

    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if not project.selected_vendor_id:
        return {"selected": False}

    # Get selected vendor user
    vendor = db.query(User).filter(User.id == project.selected_vendor_id).first()

    # Get winning quotation
    quotation = db.query(Quotation).filter(
        Quotation.project_id == project_id,
        Quotation.created_by == project.selected_vendor_id
    ).first()

    return {
        "selected": True,
        "vendor_id": project.selected_vendor_id,
        "vendor_name": vendor.username if vendor else None,
        "vendor_email": vendor.email if vendor else None,
        "selection_date": project.vendor_selection_date.isoformat() if project.vendor_selection_date else None,
        "justification": project.vendor_selection_justification,
        "quotation_id": quotation.id if quotation else None,
        "quotation_code": quotation.quotation_code if quotation else None,
        "quotation_total": float(quotation.total_price) if quotation and quotation.total_price else None,
    }


@router.post("/quotation/{quotation_id}/ai-analysis", response_model=dict)
def generate_ai_analysis(
    quotation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Trigger AI analysis for a quotation (background task).

    Creates or resets a ``VendorProposalAssessment`` row with
    ``decision = "pending"``, dispatches a Celery task to run the
    LLM-powered analysis, and immediately returns a tracking response.

    The frontend should poll ``GET /bank/vendors/assessments/{assessment_id}``
    to check progress.  When ``decision`` changes from ``"pending"`` to
    ``"analyzed"`` (or ``"error"``) the result is ready.
    """
    quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
    if not quotation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found")

    project = db.query(Project).filter(Project.id == quotation.project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Upsert an assessment row to track analysis state
    assessment = db.query(VendorProposalAssessment).filter(
        VendorProposalAssessment.quotation_id == quotation_id,
        VendorProposalAssessment.project_id   == project.id,
    ).first()

    if assessment is None:
        assessment = VendorProposalAssessment(
            project_id   = project.id,
            quotation_id = quotation_id,
            assessed_by  = current_user.id,
            decision     = "pending",
        )
        db.add(assessment)
    else:
        # Reset for re-analysis
        assessment.decision = "pending"
        assessment.notes    = None
        db.add(assessment)

    db.commit()
    db.refresh(assessment)

    # Dispatch background Celery task
    try:
        from ...tasks.ai_tasks import run_quote_ai_analysis
        task = run_quote_ai_analysis.delay(
            quotation_id  = quotation_id,
            assessment_id = assessment.id,
            baseline_id   = project.current_baseline_id,
        )
        task_id = task.id
    except Exception as exc:
        # If Celery is not available (e.g. in dev without Redis), run inline
        logger.warning(
            "Celery unavailable (%s) – running AI analysis inline (blocking)", exc
        )
        from ...tasks.ai_tasks import run_quote_ai_analysis
        run_quote_ai_analysis(
            quotation_id  = quotation_id,
            assessment_id = assessment.id,
            baseline_id   = project.current_baseline_id,
        )
        task_id = None
        # Refresh assessment after inline run
        db.refresh(assessment)

    return {
        "quotation_id":  quotation_id,
        "assessment_id": assessment.id,
        "status":        assessment.decision,
        "task_id":       task_id,
        "message":       (
            "AI analysis is running in the background. "
            "Poll GET /bank/vendors/assessments/{assessment_id} for results."
            if task_id else
            "AI analysis completed (inline run)."
        ),
    }


@router.get("/quotation/{quotation_id}/assessment", response_model=dict)
def get_quotation_assessment(
    quotation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get the current assessment/AI-analysis result for a quotation.

    Returns ``{"decision": "pending"}`` while analysis is still running.
    Returns the full assessment dict (with scores, risks, recommendations)
    once ``decision`` changes to ``"analyzed"`` or ``"error"``.
    """
    assessment = db.query(VendorProposalAssessment).filter(
        VendorProposalAssessment.quotation_id == quotation_id
    ).order_by(VendorProposalAssessment.id.desc()).first()

    if not assessment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No assessment found for this quotation"
        )

    return {
        "id": assessment.id,
        "quotation_id": assessment.quotation_id,
        "project_id": assessment.project_id,
        "decision": assessment.decision,
        "recommendation": assessment.recommendation,
        "technical_score": assessment.technical_score,
        "commercial_score": assessment.commercial_score,
        "risk_score": assessment.risk_score,
        "overall_score": assessment.overall_score,
        "risk_level": assessment.risk_level,
        "risk_factors": assessment.risk_factors,
        "strengths": assessment.strengths,
        "weaknesses": assessment.weaknesses,
        "risks": assessment.risks,
        "recommendations": assessment.recommendations,
        "price_anomalies": assessment.price_anomalies,
        "missing_items": assessment.missing_items,
        "notes": assessment.notes,
        "rank_position": assessment.rank_position,
        "total_price_vs_baseline": assessment.total_price_vs_baseline,
        "variance_percentage": float(assessment.variance_percentage) if assessment.variance_percentage else None,
        "variance_amount": float(assessment.variance_amount) if assessment.variance_amount else None,
        "assessment_date": assessment.assessment_date.isoformat() if assessment.assessment_date else None,
    }
