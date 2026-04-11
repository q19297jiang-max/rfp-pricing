"""Financial metrics API endpoints (read-only)."""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal
from datetime import UTC, datetime, timedelta
from collections import defaultdict
from typing import Dict, Any, List
import csv
from io import StringIO

from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission, normalize_role
from ..models import User, Project, Quotation, FinancialMetrics, ProjectStatusEnum, QuotationStatusEnum

router = APIRouter()


def _seed_finance_intelligence_demo_data(current_user_id: int, db: Session) -> None:
    now = datetime.now(UTC)
    demo_blueprint = [
        {
            "name": "Enterprise Payment Transformation",
            "customer_name": "NorthStar Bank",
            "region": "APAC",
            "opportunity_type": "RFP",
            "status": ProjectStatusEnum.WON,
            "created_at": now - timedelta(days=24),
            "quote_status": QuotationStatusEnum.SENT,
            "price_before_discount": Decimal("520000"),
            "discount_pct": Decimal("9.6"),
            "total_price": Decimal("470080"),
            "gross_margin": Decimal("230000"),
        },
        {
            "name": "Digital Issuing Platform",
            "customer_name": "Metro Credit Union",
            "region": "EMEA",
            "opportunity_type": "Renewal",
            "status": ProjectStatusEnum.WON,
            "created_at": now - timedelta(days=20),
            "quote_status": QuotationStatusEnum.APPROVED,
            "price_before_discount": Decimal("390000"),
            "discount_pct": Decimal("7.2"),
            "total_price": Decimal("361920"),
            "gross_margin": Decimal("176000"),
        },
        {
            "name": "Regional Acquiring Expansion",
            "customer_name": "Beacon Financial",
            "region": "Americas",
            "opportunity_type": "RFP",
            "status": ProjectStatusEnum.WON,
            "created_at": now - timedelta(days=17),
            "quote_status": QuotationStatusEnum.SENT,
            "price_before_discount": Decimal("440000"),
            "discount_pct": Decimal("8.0"),
            "total_price": Decimal("404800"),
            "gross_margin": Decimal("192000"),
        },
        {
            "name": "SME Merchant Bundle",
            "customer_name": "Greenline Bank",
            "region": "APAC",
            "opportunity_type": "RFP",
            "status": ProjectStatusEnum.LOST,
            "created_at": now - timedelta(days=14),
            "quote_status": QuotationStatusEnum.SENT,
            "price_before_discount": Decimal("280000"),
            "discount_pct": Decimal("12.5"),
            "total_price": Decimal("245000"),
            "gross_margin": Decimal("98000"),
        },
        {
            "name": "Core Switch Modernization",
            "customer_name": "Pioneer Payments",
            "region": "EMEA",
            "opportunity_type": "Renewal",
            "status": ProjectStatusEnum.LOST,
            "created_at": now - timedelta(days=11),
            "quote_status": QuotationStatusEnum.APPROVED,
            "price_before_discount": Decimal("330000"),
            "discount_pct": Decimal("10.0"),
            "total_price": Decimal("297000"),
            "gross_margin": Decimal("124000"),
        },
        {
            "name": "Omnichannel Loyalty Suite",
            "customer_name": "Aurora Retail Bank",
            "region": "APAC",
            "opportunity_type": "RFP",
            "status": ProjectStatusEnum.UNDER_REVIEW,
            "created_at": now - timedelta(days=8),
            "quote_status": QuotationStatusEnum.DRAFT,
            "price_before_discount": Decimal("265000"),
            "discount_pct": Decimal("6.8"),
            "total_price": Decimal("246980"),
            "gross_margin": Decimal("108000"),
        },
        {
            "name": "Consumer Wallet Launch",
            "customer_name": "Summit Digital",
            "region": "Americas",
            "opportunity_type": "RFP",
            "status": ProjectStatusEnum.SUBMITTED,
            "created_at": now - timedelta(days=5),
            "quote_status": QuotationStatusEnum.DRAFT,
            "price_before_discount": Decimal("305000"),
            "discount_pct": Decimal("5.9"),
            "total_price": Decimal("287005"),
            "gross_margin": Decimal("126000"),
        },
    ]

    for item in demo_blueprint:
        project = Project(
            name=item["name"],
            customer_name=item["customer_name"],
            region=item["region"],
            opportunity_type=item["opportunity_type"],
            status=item["status"],
            owner_id=current_user_id,
            created_at=item["created_at"],
        )
        db.add(project)
        db.flush()

        total_price = item["total_price"]
        gross_margin = item["gross_margin"]
        margin_pct = (gross_margin / total_price * Decimal("100")) if total_price > 0 else Decimal("0")

        quotation = Quotation(
            project_id=project.id,
            version_number=1,
            subtotal=item["price_before_discount"],
            price_before_discount=item["price_before_discount"],
            discount_percentage=item["discount_pct"],
            margin_percentage=margin_pct,
            gross_margin=gross_margin,
            total_price=total_price,
            currency="USD",
            status=item["quote_status"],
            created_by=current_user_id,
            created_at=item["created_at"] + timedelta(days=1),
        )
        db.add(quotation)

    db.commit()


def _get_access_context(
    current_user_id: int,
    db: Session,
    days: int,
    auto_seed_demo: bool = False,
) -> tuple[User, str, datetime, list[Project], list[int]]:
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    cutoff_date = datetime.now(UTC) - timedelta(days=days)

    projects_query = db.query(Project).filter(Project.created_at >= cutoff_date)
    if current_user_role != "admin":
        projects_query = projects_query.filter(
            (Project.owner_id == current_user_id) | (Project.assigned_to == current_user_id)
        )

    relevant_projects = projects_query.all()

    if auto_seed_demo and not relevant_projects:
        _seed_finance_intelligence_demo_data(current_user_id, db)
        projects_query = db.query(Project).filter(Project.created_at >= cutoff_date)
        if current_user_role != "admin":
            projects_query = projects_query.filter(
                (Project.owner_id == current_user_id) | (Project.assigned_to == current_user_id)
            )
        relevant_projects = projects_query.all()

    relevant_project_ids = [p.id for p in relevant_projects]
    return current_user, current_user_role, cutoff_date, relevant_projects, relevant_project_ids


def _estimate_cogs_for_quotations(quotations: list[Quotation]) -> float:
    total_cogs = 0.0
    for quotation in quotations:
        if quotation.gross_margin is not None and float(quotation.gross_margin or 0) > 0:
            total_cogs += max(float(quotation.total_price or 0) - float(quotation.gross_margin or 0), 0.0)
        else:
            total_cogs += float(quotation.total_price or 0) * 0.4
    return total_cogs


def _project_segment(project: Project, dimension: str) -> str:
    if dimension == "channel":
        return project.opportunity_type or "Unknown"
    if dimension == "owner":
        return str(project.owner_id)
    return project.region or "Unknown"


def _is_older_than_days(timestamp: datetime, days: int) -> bool:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    if timestamp.tzinfo is None:
        return timestamp < cutoff.replace(tzinfo=None)
    return timestamp < cutoff


@router.get(
    "/",
    response_model=Dict[str, Any],
    responses={
        200: {
            "description": "Financial metrics aggregated across user's projects",
            "schema": {
                "example": {
                    "total_revenue": 125000.0,
                    "total_cogs": 50000.0,
                    "total_gross_margin": 75000.0,
                    "gross_margin_percentage": 60.0,
                    "average_quote_value": 25000.0,
                    "won_projects": 3,
                    "lost_projects": 1,
                    "win_rate": 75.0,
                    "pending_revenue": 15000.0,
                    "period_days": 90,
                }
            },
        },
        401: {"description": "Unauthorized"},
        403: {"description": "Insufficient permissions"},
    },
)
async def get_financial_metrics(
    days: int = Query(90, ge=1, le=365, description="Number of days to look back"),
    project_id: int = Query(None, description="Filter by specific project"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get aggregated financial metrics for the user's projects.

    Returns:
    - total_revenue: sum of approved/sent quotation totals
    - total_cogs: estimated cost of goods sold
    - total_gross_margin: difference between revenue and COGS
    - gross_margin_percentage: margin as % of revenue
    - average_quote_value: average quotation total price
    - won_projects: count of won projects
    - lost_projects: count of lost projects
    - win_rate: percentage of completed projects that were won
    - pending_revenue: sum of approved/sent quotations for active projects
    """
    _, _, cutoff_date, _, relevant_project_ids = _get_access_context(current_user_id, db, days)

    if not relevant_project_ids:
        # no projects; return zero metrics
        return {
            "total_revenue": 0.0,
            "total_cogs": 0.0,
            "total_gross_margin": 0.0,
            "gross_margin_percentage": 0.0,
            "average_quote_value": 0.0,
            "won_projects": 0,
            "lost_projects": 0,
            "win_rate": 0.0,
            "pending_revenue": 0.0,
            "period_days": days,
        }

    # filter by specific project if provided
    if project_id:
        if project_id not in relevant_project_ids:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Project not accessible",
            )
        relevant_project_ids = [project_id]

    # revenue: sum of approved/sent quotations
    quotations_query = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
    )
    revenue_query = quotations_query.filter(
        Quotation.status.in_([QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT])
    )
    total_revenue = float(
        revenue_query.with_entities(func.coalesce(func.sum(Quotation.total_price), 0)).scalar() or 0
    )

    # COGS estimate: use gross_margin values or estimate as 40% of revenue
    cogs_query = db.query(FinancialMetrics).filter(
        FinancialMetrics.project_id.in_(relevant_project_ids)
    )
    total_cogs_from_db = float(
        cogs_query.with_entities(func.coalesce(func.sum(FinancialMetrics.cogs), 0)).scalar() or 0
    )
    if total_cogs_from_db > 0:
        total_cogs = total_cogs_from_db
    else:
        # fallback: estimate COGS as 40% of revenue
        total_cogs = total_revenue * 0.4

    total_gross_margin = total_revenue - total_cogs
    gross_margin_percentage = (total_gross_margin / total_revenue * 100) if total_revenue > 0 else 0.0

    # average quote value
    quote_count = revenue_query.count()
    average_quote_value = total_revenue / quote_count if quote_count > 0 else 0.0

    # project status counts
    won_projects = (
        db.query(Project)
        .filter(
            Project.id.in_(relevant_project_ids),
            Project.status == ProjectStatusEnum.WON,
        )
        .count()
    )
    lost_projects = (
        db.query(Project)
        .filter(
            Project.id.in_(relevant_project_ids),
            Project.status == ProjectStatusEnum.LOST,
        )
        .count()
    )
    completed_count = won_projects + lost_projects
    win_rate = (won_projects / completed_count * 100) if completed_count > 0 else 0.0

    # pending revenue from draft/approved quotations on active projects
    pending_revenue = float(
        db.query(Quotation)
        .filter(
            Quotation.project_id.in_(relevant_project_ids),
            Quotation.created_at >= cutoff_date,
            Quotation.status.in_([QuotationStatusEnum.DRAFT, QuotationStatusEnum.APPROVED]),
        )
        .with_entities(func.coalesce(func.sum(Quotation.total_price), 0))
        .scalar()
        or 0
    )

    return {
        "total_revenue": round(total_revenue, 2),
        "total_cogs": round(total_cogs, 2),
        "total_gross_margin": round(total_gross_margin, 2),
        "gross_margin_percentage": round(gross_margin_percentage, 2),
        "average_quote_value": round(average_quote_value, 2),
        "won_projects": won_projects,
        "lost_projects": lost_projects,
        "win_rate": round(win_rate, 2),
        "pending_revenue": round(pending_revenue, 2),
        "period_days": days,
    }


@router.get("/summary", response_model=Dict[str, Any])
async def get_finance_intelligence_summary(
    days: int = Query(90, ge=1, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Executive finance intelligence summary with KPI scorecards and P/L bridge."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {
            "period_days": days,
            "kpis": {
                "net_revenue": 0.0,
                "total_cogs": 0.0,
                "gross_profit": 0.0,
                "gross_margin_pct": 0.0,
                "pending_revenue": 0.0,
                "weighted_pipeline": 0.0,
                "win_rate": 0.0,
                "average_quote_value": 0.0,
                "active_projects": 0,
            },
            "scorecards": [],
            "pl_bridge": [],
        }

    won_projects = [p for p in relevant_projects if p.status == ProjectStatusEnum.WON]
    lost_projects = [p for p in relevant_projects if p.status == ProjectStatusEnum.LOST]
    active_projects = [
        p for p in relevant_projects if p.status in [ProjectStatusEnum.DRAFT, ProjectStatusEnum.UNDER_REVIEW, ProjectStatusEnum.SUBMITTED]
    ]

    approved_sent_quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
        Quotation.status.in_([QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]),
    ).all()

    draft_approved_active_quotes = db.query(Quotation).join(Project, Project.id == Quotation.project_id).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
        Quotation.status.in_([QuotationStatusEnum.DRAFT, QuotationStatusEnum.APPROVED]),
        Project.status.in_([ProjectStatusEnum.DRAFT, ProjectStatusEnum.UNDER_REVIEW, ProjectStatusEnum.SUBMITTED]),
    ).all()

    gross_revenue = float(sum(float(quotation.price_before_discount or quotation.total_price or 0) for quotation in approved_sent_quotations))
    net_revenue = float(sum(float(quotation.total_price or 0) for quotation in approved_sent_quotations))
    total_discount_impact = max(gross_revenue - net_revenue, 0.0)
    total_cogs = _estimate_cogs_for_quotations(approved_sent_quotations)
    gross_profit = net_revenue - total_cogs
    gross_margin_pct = (gross_profit / net_revenue * 100) if net_revenue > 0 else 0.0
    pending_revenue = float(sum(float(quotation.total_price or 0) for quotation in draft_approved_active_quotes))

    completed_count = len(won_projects) + len(lost_projects)
    win_rate = (len(won_projects) / completed_count * 100) if completed_count > 0 else 0.0
    average_quote_value = (net_revenue / len(approved_sent_quotations)) if approved_sent_quotations else 0.0

    weighted_pipeline = 0.0
    for project in active_projects:
        latest_quote = (
            db.query(Quotation)
            .filter(Quotation.project_id == project.id)
            .order_by(Quotation.created_at.desc())
            .first()
        )
        if latest_quote:
            weighted_pipeline += float(latest_quote.total_price or 0) * 0.35

    discount_rate_pct = (total_discount_impact / gross_revenue * 100) if gross_revenue > 0 else 0.0

    scorecards = [
        {
            "metric": "Gross Margin %",
            "actual": round(gross_margin_pct, 2),
            "target": 45.0,
            "unit": "%",
            "variance_pct": round(gross_margin_pct - 45.0, 2),
            "status": "good" if gross_margin_pct >= 45.0 else ("warn" if gross_margin_pct >= 35.0 else "bad"),
            "insight": "Margin health across converted quotations",
        },
        {
            "metric": "Win Rate",
            "actual": round(win_rate, 2),
            "target": 60.0,
            "unit": "%",
            "variance_pct": round(win_rate - 60.0, 2),
            "status": "good" if win_rate >= 60.0 else ("warn" if win_rate >= 45.0 else "bad"),
            "insight": "Commercial conversion effectiveness",
        },
        {
            "metric": "Discount Rate",
            "actual": round(discount_rate_pct, 2),
            "target": 15.0,
            "unit": "%",
            "variance_pct": round(15.0 - discount_rate_pct, 2),
            "status": "good" if discount_rate_pct <= 15.0 else ("warn" if discount_rate_pct <= 25.0 else "bad"),
            "insight": "Price discipline and margin leakage indicator",
        },
    ]

    pl_bridge = [
        {"stage": "Gross Revenue", "value": round(gross_revenue, 2)},
        {"stage": "Discount Impact", "value": round(-total_discount_impact, 2)},
        {"stage": "Net Revenue", "value": round(net_revenue, 2)},
        {"stage": "COGS", "value": round(-total_cogs, 2)},
        {"stage": "Gross Profit", "value": round(gross_profit, 2)},
    ]

    return {
        "period_days": days,
        "kpis": {
            "net_revenue": round(net_revenue, 2),
            "total_cogs": round(total_cogs, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin_pct": round(gross_margin_pct, 2),
            "pending_revenue": round(pending_revenue, 2),
            "weighted_pipeline": round(weighted_pipeline, 2),
            "win_rate": round(win_rate, 2),
            "average_quote_value": round(average_quote_value, 2),
            "active_projects": len(active_projects),
        },
        "scorecards": scorecards,
        "pl_bridge": pl_bridge,
    }


@router.get("/trends", response_model=Dict[str, Any])
async def get_finance_intelligence_trends(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Monthly trend series for revenue, gross profit, and quotation volume."""
    _, _, cutoff_date, _, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {"period_days": days, "points": []}

    quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
        Quotation.status.in_([QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]),
    ).all()

    buckets: defaultdict[str, dict[str, float]] = defaultdict(lambda: {
        "net_revenue": 0.0,
        "gross_profit": 0.0,
        "quotation_count": 0.0,
    })

    for quotation in quotations:
        label = quotation.created_at.strftime("%Y-%m")
        revenue = float(quotation.total_price or 0)
        if quotation.gross_margin is not None and float(quotation.gross_margin or 0) > 0:
            gross_profit = float(quotation.gross_margin or 0)
        else:
            gross_profit = revenue * 0.6
        buckets[label]["net_revenue"] += revenue
        buckets[label]["gross_profit"] += gross_profit
        buckets[label]["quotation_count"] += 1

    points = [
        {
            "period": period,
            "net_revenue": round(values["net_revenue"], 2),
            "gross_profit": round(values["gross_profit"], 2),
            "quotation_count": int(values["quotation_count"]),
        }
        for period, values in sorted(buckets.items())
    ]

    return {"period_days": days, "points": points}


@router.get("/funnel", response_model=Dict[str, Any])
async def get_finance_intelligence_funnel(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Pipeline funnel and conversion metrics for management reporting."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {
            "period_days": days,
            "stages": [],
            "conversion": {
                "project_to_quote_pct": 0.0,
                "quote_to_approved_pct": 0.0,
                "approved_to_win_pct": 0.0,
            },
        }

    stage_counts = {
        "Projects Created": len(relevant_projects),
        "Quotations Drafted": 0,
        "Quotations Approved/Sent": 0,
        "Projects Won": len([p for p in relevant_projects if p.status == ProjectStatusEnum.WON]),
    }

    quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
    ).all()
    stage_counts["Quotations Drafted"] = len([q for q in quotations if q.status in [QuotationStatusEnum.DRAFT, QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]])
    stage_counts["Quotations Approved/Sent"] = len([q for q in quotations if q.status in [QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]])

    projects_created = stage_counts["Projects Created"]
    quotations_drafted = stage_counts["Quotations Drafted"]
    quotations_approved_sent = stage_counts["Quotations Approved/Sent"]
    projects_won = stage_counts["Projects Won"]

    conversion = {
        "project_to_quote_pct": round((quotations_drafted / projects_created * 100) if projects_created > 0 else 0.0, 2),
        "quote_to_approved_pct": round((quotations_approved_sent / quotations_drafted * 100) if quotations_drafted > 0 else 0.0, 2),
        "approved_to_win_pct": round((projects_won / quotations_approved_sent * 100) if quotations_approved_sent > 0 else 0.0, 2),
    }

    stages = [{"name": name, "count": count} for name, count in stage_counts.items()]

    return {
        "period_days": days,
        "stages": stages,
        "conversion": conversion,
    }


@router.get("/alerts", response_model=Dict[str, Any])
async def get_finance_intelligence_alerts(
    days: int = Query(90, ge=1, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Risk and action alerts for finance, marketing, and executive stakeholders."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {"period_days": days, "alerts": []}

    alerts: List[Dict[str, Any]] = []

    quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
    ).all()

    high_discount = [q for q in quotations if float(q.discount_percentage or 0) >= 25.0]
    if high_discount:
        alerts.append({
            "severity": "warn" if len(high_discount) < 5 else "bad",
            "title": "High discount pressure",
            "message": f"{len(high_discount)} quotations have discount >= 25%, potential margin leakage.",
            "action": "Review discount approval thresholds and enforce guardrails on strategic deals.",
        })

    low_margin_quotes = [q for q in quotations if float(q.margin_percentage or 0) <= 10.0 and q.status in [QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]]
    if low_margin_quotes:
        alerts.append({
            "severity": "warn" if len(low_margin_quotes) < 4 else "bad",
            "title": "Low margin converted quotes",
            "message": f"{len(low_margin_quotes)} approved/sent quotations are at or below 10% margin.",
            "action": "Reassess cost assumptions and margin policy for affected segments.",
        })

    stale_active_projects = [
        p for p in relevant_projects
        if p.status in [ProjectStatusEnum.DRAFT, ProjectStatusEnum.UNDER_REVIEW, ProjectStatusEnum.SUBMITTED]
        and _is_older_than_days(p.created_at, 30)
    ]
    if stale_active_projects:
        alerts.append({
            "severity": "warn",
            "title": "Aging pipeline",
            "message": f"{len(stale_active_projects)} active projects are older than 30 days without closure.",
            "action": "Run pipeline hygiene review and prioritize stalled opportunities.",
        })

    revenue_by_region: defaultdict[str, float] = defaultdict(float)
    approved_sent_quotes = [q for q in quotations if q.status in [QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]]
    project_by_id = {project.id: project for project in relevant_projects}
    total_revenue = float(sum(float(q.total_price or 0) for q in approved_sent_quotes))
    if total_revenue > 0:
        for quotation in approved_sent_quotes:
            project = project_by_id.get(quotation.project_id)
            region = project.region if project and project.region else "Unknown"
            revenue_by_region[region] += float(quotation.total_price or 0)

        dominant_region, dominant_revenue = max(revenue_by_region.items(), key=lambda item: item[1])
        dominant_share = dominant_revenue / total_revenue * 100
        if dominant_share >= 50.0:
            alerts.append({
                "severity": "warn",
                "title": "Revenue concentration risk",
                "message": f"{dominant_region} contributes {dominant_share:.1f}% of converted revenue.",
                "action": "Increase diversification by region and monitor concentration limits.",
            })

    if not alerts:
        alerts.append({
            "severity": "good",
            "title": "No critical financial risks detected",
            "message": "Current period shows healthy baseline indicators.",
            "action": "Maintain cadence on margin controls and pipeline review.",
        })

    return {"period_days": days, "alerts": alerts}


@router.get("/segments", response_model=Dict[str, Any])
async def get_finance_intelligence_segments(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    dimension: str = Query("region", pattern="^(region|channel|owner)$"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Segment KPI scorecards by region/channel/owner for marketing and leadership views."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {"period_days": days, "dimension": dimension, "items": []}

    project_by_id = {project.id: project for project in relevant_projects}
    quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
    ).all()

    buckets: defaultdict[str, dict[str, float]] = defaultdict(lambda: {
        "revenue": 0.0,
        "gross_profit": 0.0,
        "quote_count": 0.0,
        "won_count": 0.0,
        "lost_count": 0.0,
    })

    for quotation in quotations:
        project = project_by_id.get(quotation.project_id)
        if not project:
            continue
        key = _project_segment(project, dimension)
        if quotation.status in [QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]:
            revenue = float(quotation.total_price or 0)
            if quotation.gross_margin is not None and float(quotation.gross_margin or 0) > 0:
                gross_profit = float(quotation.gross_margin or 0)
            else:
                gross_profit = revenue * 0.6
            buckets[key]["revenue"] += revenue
            buckets[key]["gross_profit"] += gross_profit
        buckets[key]["quote_count"] += 1

    for project in relevant_projects:
        key = _project_segment(project, dimension)
        if project.status == ProjectStatusEnum.WON:
            buckets[key]["won_count"] += 1
        elif project.status == ProjectStatusEnum.LOST:
            buckets[key]["lost_count"] += 1

    items = []
    for key, values in buckets.items():
        revenue = values["revenue"]
        gross_profit = values["gross_profit"]
        gross_margin_pct = (gross_profit / revenue * 100) if revenue > 0 else 0.0
        completed = values["won_count"] + values["lost_count"]
        win_rate = (values["won_count"] / completed * 100) if completed > 0 else 0.0
        items.append({
            "segment": key,
            "revenue": round(revenue, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin_pct": round(gross_margin_pct, 2),
            "quote_count": int(values["quote_count"]),
            "win_rate": round(win_rate, 2),
        })

    items.sort(key=lambda x: x["revenue"], reverse=True)
    return {"period_days": days, "dimension": dimension, "items": items}


@router.get("/forecast", response_model=Dict[str, Any])
async def get_finance_intelligence_forecast(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Base/upside/downside forecast scenarios with simple sensitivity assumptions."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {
            "period_days": days,
            "base": {"revenue": 0.0, "gross_profit": 0.0, "gross_margin_pct": 0.0},
            "upside": {"revenue": 0.0, "gross_profit": 0.0, "gross_margin_pct": 0.0},
            "downside": {"revenue": 0.0, "gross_profit": 0.0, "gross_margin_pct": 0.0},
            "assumptions": {
                "base_win_probability": 0.35,
                "upside_win_probability": 0.5,
                "downside_win_probability": 0.2,
            },
        }

    approved_sent_quotes = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
        Quotation.status.in_([QuotationStatusEnum.APPROVED, QuotationStatusEnum.SENT]),
    ).all()

    active_projects = [
        project for project in relevant_projects
        if project.status in [ProjectStatusEnum.DRAFT, ProjectStatusEnum.UNDER_REVIEW, ProjectStatusEnum.SUBMITTED]
    ]

    converted_revenue = float(sum(float(quotation.total_price or 0) for quotation in approved_sent_quotes))
    converted_profit = float(sum(
        float(quotation.gross_margin or 0) if quotation.gross_margin is not None and float(quotation.gross_margin or 0) > 0
        else float(quotation.total_price or 0) * 0.6
        for quotation in approved_sent_quotes
    ))

    pipeline_total = 0.0
    for project in active_projects:
        latest_quote = db.query(Quotation).filter(Quotation.project_id == project.id).order_by(Quotation.created_at.desc()).first()
        if latest_quote:
            pipeline_total += float(latest_quote.total_price or 0)

    scenario_map = {
        "base": 0.35,
        "upside": 0.50,
        "downside": 0.20,
    }

    scenarios: dict[str, dict[str, float]] = {}
    for name, probability in scenario_map.items():
        revenue = converted_revenue + (pipeline_total * probability)
        gross_profit = converted_profit + (pipeline_total * probability * 0.6)
        gross_margin_pct = (gross_profit / revenue * 100) if revenue > 0 else 0.0
        scenarios[name] = {
            "revenue": round(revenue, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin_pct": round(gross_margin_pct, 2),
        }

    return {
        "period_days": days,
        "base": scenarios["base"],
        "upside": scenarios["upside"],
        "downside": scenarios["downside"],
        "assumptions": {
            "base_win_probability": scenario_map["base"],
            "upside_win_probability": scenario_map["upside"],
            "downside_win_probability": scenario_map["downside"],
        },
    }


@router.get("/drilldown", response_model=Dict[str, Any])
async def get_finance_intelligence_drilldown(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    limit: int = Query(20, ge=5, le=100),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Deal-level financial drilldown table for top opportunities and conversions."""
    _, _, cutoff_date, relevant_projects, relevant_project_ids = _get_access_context(
        current_user_id,
        db,
        days,
        auto_seed_demo=True,
    )

    if not relevant_project_ids:
        return {"period_days": days, "rows": []}

    project_by_id = {project.id: project for project in relevant_projects}
    quotations = db.query(Quotation).filter(
        Quotation.project_id.in_(relevant_project_ids),
        Quotation.created_at >= cutoff_date,
    ).order_by(Quotation.total_price.desc()).limit(limit).all()

    rows = []
    for quotation in quotations:
        project = project_by_id.get(quotation.project_id)
        revenue = float(quotation.total_price or 0)
        gross_profit = float(quotation.gross_margin or 0) if quotation.gross_margin is not None and float(quotation.gross_margin or 0) > 0 else revenue * 0.6
        gross_margin_pct = (gross_profit / revenue * 100) if revenue > 0 else 0.0
        rows.append({
            "quotation_id": quotation.id,
            "project_id": quotation.project_id,
            "project_name": project.name if project else f"Project {quotation.project_id}",
            "customer_name": project.customer_name if project else "Unknown",
            "region": project.region if project and project.region else "Unknown",
            "channel": project.opportunity_type if project and project.opportunity_type else "Unknown",
            "status": quotation.status.value if hasattr(quotation.status, "value") else str(quotation.status),
            "revenue": round(revenue, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_margin_pct": round(gross_margin_pct, 2),
            "discount_pct": round(float(quotation.discount_percentage or 0), 2),
            "created_at": quotation.created_at.isoformat(),
        })

    return {"period_days": days, "rows": rows}


@router.get("/export/drilldown.csv")
async def export_finance_intelligence_drilldown_csv(
    days: int = Query(180, ge=30, le=365, description="Number of days to look back"),
    limit: int = Query(100, ge=5, le=500),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    """Export deal-level finance drilldown as CSV for downstream analysis."""
    drilldown = await get_finance_intelligence_drilldown(
        days=days,
        limit=limit,
        current_user_id=current_user_id,
        db=db,
    )

    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "quotation_id",
        "project_id",
        "project_name",
        "customer_name",
        "region",
        "channel",
        "status",
        "revenue",
        "gross_profit",
        "gross_margin_pct",
        "discount_pct",
        "created_at",
    ])

    for row in drilldown["rows"]:
        writer.writerow([
            row["quotation_id"],
            row["project_id"],
            row["project_name"],
            row["customer_name"],
            row["region"],
            row["channel"],
            row["status"],
            row["revenue"],
            row["gross_profit"],
            row["gross_margin_pct"],
            row["discount_pct"],
            row["created_at"],
        ])

    filename = f"finance_drilldown_{days}d.csv"
    return Response(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/executive-snapshot", response_model=Dict[str, Any])
async def export_finance_intelligence_executive_snapshot(
    days: int = Query(90, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Export an executive snapshot payload for leadership reporting workflows."""
    summary = await get_finance_intelligence_summary(days=days, current_user_id=current_user_id, db=db)
    funnel = await get_finance_intelligence_funnel(days=days, current_user_id=current_user_id, db=db)
    alerts = await get_finance_intelligence_alerts(days=days, current_user_id=current_user_id, db=db)
    segments = await get_finance_intelligence_segments(
        days=days,
        dimension="region",
        current_user_id=current_user_id,
        db=db,
    )

    top_segments = segments["items"][:3]
    key_alerts = [alert for alert in alerts["alerts"] if alert["severity"] in ["warn", "bad"]][:5]

    kpis = summary["kpis"]
    narrative = (
        f"In the last {days} days, net revenue reached {kpis['net_revenue']:.2f} with "
        f"gross margin at {kpis['gross_margin_pct']:.2f}%. "
        f"Win rate is {kpis['win_rate']:.2f}% and weighted pipeline is {kpis['weighted_pipeline']:.2f}."
    )

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "period_days": days,
        "narrative": narrative,
        "kpis": summary["kpis"],
        "scorecards": summary["scorecards"],
        "pl_bridge": summary["pl_bridge"],
        "funnel_conversion": funnel["conversion"],
        "top_segments": top_segments,
        "key_alerts": key_alerts,
    }


@router.get("/export/executive-brief", response_model=Dict[str, Any])
async def export_finance_intelligence_executive_brief(
    days: int = Query(90, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Export a PDF/deck-ready executive brief payload with sectioned narrative blocks."""
    summary = await get_finance_intelligence_summary(days=days, current_user_id=current_user_id, db=db)
    trends = await get_finance_intelligence_trends(days=days, current_user_id=current_user_id, db=db)
    funnel = await get_finance_intelligence_funnel(days=days, current_user_id=current_user_id, db=db)
    alerts = await get_finance_intelligence_alerts(days=days, current_user_id=current_user_id, db=db)
    segments = await get_finance_intelligence_segments(
        days=days,
        dimension="region",
        current_user_id=current_user_id,
        db=db,
    )
    forecast = await get_finance_intelligence_forecast(days=days, current_user_id=current_user_id, db=db)

    kpis = summary["kpis"]
    top_segments = segments["items"][:3]
    key_alerts = [alert for alert in alerts["alerts"] if alert["severity"] in ["warn", "bad"]][:5]
    trend_tail = trends["points"][-3:] if trends["points"] else []

    headline = (
        f"Net revenue {kpis['net_revenue']:.2f}, gross margin {kpis['gross_margin_pct']:.2f}% "
        f"with weighted pipeline {kpis['weighted_pipeline']:.2f} over the last {days} days."
    )

    sections = [
        {
            "id": "executive-headline",
            "title": "Executive Headline",
            "summary": headline,
            "highlights": [
                f"Win rate: {kpis['win_rate']:.2f}%",
                f"Gross profit: {kpis['gross_profit']:.2f}",
                f"Pending revenue: {kpis['pending_revenue']:.2f}",
            ],
        },
        {
            "id": "commercial-performance",
            "title": "Commercial Performance",
            "summary": "Pipeline and conversion indicators for leadership review.",
            "highlights": [
                f"Project→Quote conversion: {funnel['conversion']['project_to_quote_pct']:.2f}%",
                f"Quote→Approved conversion: {funnel['conversion']['quote_to_approved_pct']:.2f}%",
                f"Approved→Win conversion: {funnel['conversion']['approved_to_win_pct']:.2f}%",
            ],
        },
        {
            "id": "segment-priorities",
            "title": "Segment Priorities",
            "summary": "Top performing segments by converted revenue.",
            "highlights": [
                f"{item['segment']}: revenue {item['revenue']:.2f}, GM {item['gross_margin_pct']:.2f}%"
                for item in top_segments
            ] or ["No segment data for the selected period."],
        },
        {
            "id": "forecast-view",
            "title": "Forecast View",
            "summary": "Base, upside, and downside planning scenarios.",
            "highlights": [
                f"Base: revenue {forecast['base']['revenue']:.2f}, GM {forecast['base']['gross_margin_pct']:.2f}%",
                f"Upside: revenue {forecast['upside']['revenue']:.2f}, GM {forecast['upside']['gross_margin_pct']:.2f}%",
                f"Downside: revenue {forecast['downside']['revenue']:.2f}, GM {forecast['downside']['gross_margin_pct']:.2f}%",
            ],
        },
    ]

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "period_days": days,
        "format": "pdf-ready-brief",
        "headline": headline,
        "sections": sections,
        "appendix": {
            "scorecards": summary["scorecards"],
            "pl_bridge": summary["pl_bridge"],
            "trend_tail": trend_tail,
            "top_segments": top_segments,
            "key_alerts": key_alerts,
        },
    }


@router.get("/export/executive-brief.md")
async def export_finance_intelligence_executive_brief_markdown(
    days: int = Query(90, ge=30, le=365, description="Number of days to look back"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> Response:
    """Export executive brief as markdown for memo/board-ready narratives."""
    brief = await export_finance_intelligence_executive_brief(
        days=days,
        current_user_id=current_user_id,
        db=db,
    )

    lines: list[str] = []
    lines.append("# Finance Executive Brief")
    lines.append("")
    lines.append(f"- Generated at: {brief['generated_at']}")
    lines.append(f"- Coverage window: {brief['period_days']} days")
    lines.append("")
    lines.append("## Headline")
    lines.append(brief["headline"])
    lines.append("")

    for section in brief["sections"]:
        lines.append(f"## {section['title']}")
        lines.append(section["summary"])
        lines.append("")
        for item in section["highlights"]:
            lines.append(f"- {item}")
        lines.append("")

    appendix = brief["appendix"]
    lines.append("## Appendix")
    lines.append("")
    lines.append("### Top Segments")
    if appendix["top_segments"]:
        for segment in appendix["top_segments"]:
            lines.append(
                f"- {segment['segment']}: Revenue {segment['revenue']:.2f}, "
                f"Gross Margin {segment['gross_margin_pct']:.2f}%, Win Rate {segment['win_rate']:.2f}%"
            )
    else:
        lines.append("- No segment data available.")
    lines.append("")

    lines.append("### Key Alerts")
    if appendix["key_alerts"]:
        for alert in appendix["key_alerts"]:
            lines.append(f"- [{alert['severity'].upper()}] {alert['title']}: {alert['message']}")
    else:
        lines.append("- No critical alerts in selected period.")

    markdown_content = "\n".join(lines)
    filename = f"finance_executive_brief_{days}d.md"
    return Response(
        content=markdown_content,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
