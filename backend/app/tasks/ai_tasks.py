"""Celery tasks for AI-powered vendor quote analysis.

This module provides a background Celery task that performs AI analysis of
vendor quotations against a project baseline.  The result is persisted to the
``VendorProposalAssessment`` table so the frontend can poll for it.

Task lifecycle
--------------
1. API endpoint receives POST /bank/vendors/quotation/{id}/ai-analysis
2. Endpoint creates (or resets) a ``VendorProposalAssessment`` record with
   ``decision = "pending"`` and dispatches this task.
3. Task runs the ``QuoteAnalyzer`` (LLM with rule-based fallback).
4. On success the assessment row is updated with the analysis result.
5. On failure the row is marked with ``decision = "error"`` and the error
   message is stored in ``notes``.
"""

import asyncio
import json
import logging
from typing import Any, Dict, Optional

from celery import shared_task

from ..core.database import SessionLocal
from ..models import Project, Quotation, User
from ..models.bank_side import ProjectBaseline, VendorProposalAssessment
from ..services.ai.analysis import QuoteAnalyzer

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _quotation_to_dict(quotation: Quotation) -> Dict[str, Any]:
    """Convert a Quotation ORM object to the dict format expected by QuoteAnalyzer."""
    line_items = []
    for li in getattr(quotation, "line_items", []):
        line_items.append({
            "name":       getattr(li, "description", "") or getattr(li, "name", ""),
            "unit_price": float(getattr(li, "unit_price", 0) or 0),
            "quantity":   int(getattr(li, "quantity", 1) or 1),
        })

    return {
        "id":          quotation.id,
        "total_price": float(quotation.total_price or 0),
        "line_items":  line_items,
        "breakdown":   quotation.breakdown if hasattr(quotation, "breakdown") else {},
        "notes":       quotation.notes if hasattr(quotation, "notes") else "",
    }


def _baseline_to_dict(baseline: ProjectBaseline) -> Dict[str, Any]:
    """Convert a ProjectBaseline ORM object to the dict expected by QuoteAnalyzer."""
    ai_prediction = baseline.ai_prediction or {}
    breakdown = ai_prediction.get("cost_breakdown") or {}

    return {
        "id":                   baseline.id,
        "estimated_total_cost": float(baseline.estimated_total_cost or 0),
        "breakdown":            breakdown,
        "estimation_data":      baseline.estimation_data or {},
    }


def _derive_risk_level(analysis: Dict[str, Any]) -> str:
    """Derive a simple risk level string from analysis output."""
    risk_factors = analysis.get("risk_factors", [])
    if not risk_factors:
        return "low"
    severities = [f.get("severity", "low") for f in risk_factors if isinstance(f, dict)]
    if "high" in severities:
        return "high"
    if "medium" in severities:
        return "medium"
    return "low"


def _derive_variance(
    quote_total: float,
    baseline_total: float,
) -> tuple[str, float, float]:
    """Return (vs_baseline_label, variance_pct, variance_amount)."""
    if baseline_total == 0:
        return "within_range", 0.0, 0.0
    variance = quote_total - baseline_total
    variance_pct = (variance / baseline_total) * 100
    if variance_pct > 10:
        label = "above"
    elif variance_pct < -10:
        label = "below"
    else:
        label = "within_range"
    return label, round(abs(variance_pct), 2), round(abs(variance), 2)


# ---------------------------------------------------------------------------
# Celery task
# ---------------------------------------------------------------------------

@shared_task(
    bind=True,
    name="app.tasks.ai_tasks.run_quote_ai_analysis",
    max_retries=2,
    default_retry_delay=30,
    acks_late=True,
)
def run_quote_ai_analysis(
    self,
    quotation_id: int,
    assessment_id: int,
    baseline_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Analyse a vendor quotation with the AI service and store the result.

    Args:
        quotation_id:  ID of the ``Quotation`` to analyse.
        assessment_id: ID of the ``VendorProposalAssessment`` to update.
        baseline_id:   Optional explicit baseline ID.  If omitted the task
                       uses the project's ``current_baseline_id``.

    Returns:
        A summary dict (also visible in Celery result backend).

    Raises:
        Retried on transient errors up to ``max_retries`` times.
    """
    db = SessionLocal()
    try:
        # ----------------------------------------------------------------
        # 1. Load records
        # ----------------------------------------------------------------
        quotation = db.query(Quotation).filter(Quotation.id == quotation_id).first()
        if not quotation:
            raise ValueError(f"Quotation {quotation_id} not found")

        assessment = db.query(VendorProposalAssessment).filter(
            VendorProposalAssessment.id == assessment_id
        ).first()
        if not assessment:
            raise ValueError(f"Assessment {assessment_id} not found")

        project = db.query(Project).filter(Project.id == quotation.project_id).first()
        if not project:
            raise ValueError(f"Project for quotation {quotation_id} not found")

        # ----------------------------------------------------------------
        # 2. Resolve baseline
        # ----------------------------------------------------------------
        if baseline_id:
            baseline = db.query(ProjectBaseline).filter(
                ProjectBaseline.id == baseline_id
            ).first()
        else:
            baseline = (
                db.query(ProjectBaseline)
                .filter(
                    ProjectBaseline.project_id == project.id,
                    ProjectBaseline.approval_stage == "approved",
                )
                .order_by(ProjectBaseline.id.desc())
                .first()
            )

        # ----------------------------------------------------------------
        # 3. Resolve supplier name
        # ----------------------------------------------------------------
        supplier_name = "Unknown Supplier"
        if quotation.created_by:
            supplier = db.query(User).filter(User.id == quotation.created_by).first()
            if supplier:
                supplier_name = supplier.username

        # ----------------------------------------------------------------
        # 4. Run AI analysis (async → sync bridge)
        # ----------------------------------------------------------------
        quote_data    = _quotation_to_dict(quotation)
        baseline_data = _baseline_to_dict(baseline) if baseline else {}

        analyzer = QuoteAnalyzer(db=db)
        analysis = asyncio.run(
            analyzer.analyze(
                quote_data=quote_data,
                baseline_data=baseline_data,
                supplier_name=supplier_name,
            )
        )

        # ----------------------------------------------------------------
        # 5. Map analysis result → assessment fields
        # ----------------------------------------------------------------
        quote_total    = quote_data["total_price"]
        baseline_total = baseline_data.get("estimated_total_cost", 0)

        vs_baseline, variance_pct, variance_amount = _derive_variance(
            quote_total, baseline_total
        )

        # Override with LLM output if available (it may be more accurate)
        vs_baseline    = analysis.get("total_price_vs_baseline", vs_baseline)
        variance_pct   = float(analysis.get("variance_percentage", variance_pct))
        variance_amount = float(analysis.get("variance_amount", variance_amount))

        risk_level = _derive_risk_level(analysis)

        # Compute a simple overall score (0-100) from the recommendation
        rec_score_map = {"recommended": 80, "conditional": 55, "not_recommended": 30}
        recommendation = analysis.get("recommendation", "conditional")
        base_score = rec_score_map.get(recommendation, 55)

        # Adjust for variance
        if vs_baseline == "below":
            base_score = min(100, base_score + 10)
        elif vs_baseline == "above":
            base_score = max(0, base_score - 10)

        # ----------------------------------------------------------------
        # 6. Persist to assessment row
        # ----------------------------------------------------------------
        assessment.total_price_vs_baseline = vs_baseline
        assessment.variance_percentage     = variance_pct
        assessment.variance_amount         = variance_amount
        assessment.risk_level              = risk_level
        assessment.risk_factors            = analysis.get("risk_factors", [])
        assessment.price_anomalies         = analysis.get("anomalies", [])
        assessment.missing_items           = analysis.get("missing_items", [])
        assessment.recommendation          = recommendation
        assessment.overall_score           = base_score
        assessment.notes                   = (
            (assessment.notes or "")
            + f"\n\n[AI Analysis]\n{analysis.get('justification', '')}"
        ).strip()
        # Mark analysis complete
        assessment.decision = "analyzed"

        db.add(assessment)
        db.commit()

        logger.info(
            "AI analysis complete: quotation=%d assessment=%d recommendation=%s score=%d",
            quotation_id, assessment_id, recommendation, base_score,
        )

        return {
            "quotation_id":   quotation_id,
            "assessment_id":  assessment_id,
            "recommendation": recommendation,
            "overall_score":  base_score,
            "risk_level":     risk_level,
            "vs_baseline":    vs_baseline,
            "variance_pct":   variance_pct,
        }

    except Exception as exc:
        logger.error(
            "AI analysis failed: quotation=%d error=%s",
            quotation_id, exc,
            exc_info=True,
        )
        # Persist error state so the UI doesn't wait forever
        try:
            assessment = db.query(VendorProposalAssessment).filter(
                VendorProposalAssessment.id == assessment_id
            ).first()
            if assessment:
                assessment.decision = "error"
                assessment.notes    = (
                    (assessment.notes or "")
                    + f"\n\n[AI Analysis Error]\n{exc}"
                ).strip()
                db.add(assessment)
                db.commit()
        except Exception:
            pass  # Don't shadow the original error

        raise self.retry(exc=exc)

    finally:
        db.close()
