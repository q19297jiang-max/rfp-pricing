"""Bank-side API endpoints for benchmark data exploration."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from typing import List, Optional, Dict, Any

from ...core.database import get_db
from ...core.auth import get_current_user
from ...models import Project, Quotation, ProjectBaseline, User
from ...models.bank_side import ProjectBenchmark
from .deps import require_bank_role

router = APIRouter(prefix="/bank/benchmarks", tags=["bank-benchmarks"], dependencies=[Depends(require_bank_role)])


# ============================================
# Schemas
# ============================================

from pydantic import BaseModel, Field
from typing import Optional, List


class BenchmarkFilter(BaseModel):
    """Filter criteria for benchmark queries."""
    project_type: Optional[str] = None
    region: Optional[str] = None
    organization_type: Optional[str] = None
    min_volume: Optional[float] = None
    max_volume: Optional[float] = None
    year: Optional[int] = None


class BenchmarkComparison(BaseModel):
    """Compare a project against benchmarks."""
    project_id: int
    baseline_id: Optional[int] = None
    comparison_metrics: Optional[List[str]] = None


# ============================================
# Helper Functions
# ============================================

def get_baselines_as_benchmarks(db: Session) -> List[Dict[str, Any]]:
    """Get approved baselines to use as benchmarks."""
    baselines = db.query(ProjectBaseline).filter(
        ProjectBaseline.approval_stage == "approved"
    ).all()

    return [
        {
            "id": b.id,
            "project_id": b.project_id,
            "baseline_name": b.baseline_name,
            "estimated_cost": float(b.estimated_total_cost) if b.estimated_total_cost else 0,
            "estimated_hours": b.estimated_effort_hours,
            "estimated_weeks": b.estimated_duration_weeks,
            "estimation_data": b.estimation_data or {},
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in baselines
    ]


def get_quotations_as_benchmarks(db: Session) -> List[Dict[str, Any]]:
    """Get sent quotations to use as pricing benchmarks."""
    quotations = db.query(Quotation).filter(
        Quotation.status == "sent"
    ).all()

    return [
        {
            "id": q.id,
            "project_id": q.project_id,
            "total_price": float(q.total_price) if q.total_price else 0,
            "subtotal": float(q.subtotal) if q.subtotal else 0,
            "margin_percentage": float(q.margin_percentage) if q.margin_percentage else 0,
            "gross_margin": float(q.gross_margin) if q.gross_margin else 0,
            "currency": q.currency,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in quotations
    ]


# ============================================
# Endpoints
# ============================================

@router.get("/projects", response_model=List[dict])
def get_benchmark_projects(
    project_type: Optional[str] = None,
    region: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get projects that can be used as benchmarks.

    Returns projects with approved baselines or sent quotations.
    """
    query = db.query(Project).filter(
        or_(
            Project.current_baseline_id.isnot(None),
            Project.rfp_status == "published"
        )
    )

    # Apply filters
    if project_type:
        # Extract project type from estimation data if available
        query = query.join(ProjectBaseline).filter(
            ProjectBaseline.project_id == Project.id
        )

    if region:
        query = query.filter(Project.region == region)

    projects = query.limit(limit).all()

    result = []
    for project in projects:
        project_data = {
            "id": project.id,
            "name": project.name,
            "customer_name": project.customer_name,
            "region": project.region,
            "opportunity_type": project.opportunity_type,
            "status": project.status.value if hasattr(project.status, 'value') else project.status,
            "created_at": project.created_at.isoformat() if project.created_at else None,
        }

        # Add baseline data if available
        if project.current_baseline_id:
            baseline = db.query(ProjectBaseline).filter(
                ProjectBaseline.id == project.current_baseline_id
            ).first()
            if baseline:
                project_data["baseline"] = {
                    "id": baseline.id,
                    "name": baseline.baseline_name,
                    "estimated_cost": float(baseline.estimated_total_cost) if baseline.estimated_total_cost else 0,
                    "estimated_weeks": baseline.estimated_duration_weeks,
                }

        result.append(project_data)

    return result


@router.get("/baselines", response_model=List[dict])
def get_baseline_benchmarks(
    project_type: Optional[str] = None,
    min_cost: Optional[float] = None,
    max_cost: Optional[float] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get approved baselines for benchmarking."""
    query = db.query(ProjectBaseline).filter(
        ProjectBaseline.approval_stage == "approved"
    )

    # Filter by project type from estimation data
    if project_type:
        query = query.filter(
            ProjectBaseline.estimation_data["projectType"].astext == project_type
        )

    # Filter by cost range
    if min_cost:
        query = query.filter(ProjectBaseline.estimated_total_cost >= min_cost)
    if max_cost:
        query = query.filter(ProjectBaseline.estimated_total_cost <= max_cost)

    baselines = query.order_by(ProjectBaseline.estimated_total_cost).limit(limit).all()

    return [
        {
            "id": b.id,
            "project_id": b.project_id,
            "baseline_name": b.baseline_name,
            "description": b.description,
            "estimated_cost": float(b.estimated_total_cost) if b.estimated_total_cost else 0,
            "estimated_hours": b.estimated_effort_hours,
            "estimated_weeks": b.estimated_duration_weeks,
            "confidence_level": b.confidence_level,
            "project_type": (b.estimation_data or {}).get("projectType"),
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in baselines
    ]


@router.get("/quotations", response_model=List[dict])
def get_quotation_benchmarks(
    project_type: Optional[str] = None,
    region: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get sent quotations for pricing benchmarks."""
    query = db.query(Quotation).filter(
        Quotation.status == "sent"
    ).join(Project)

    if project_type:
        # Filter by project type via the project's approved baseline estimation data
        query = query.join(Project, Quotation.project_id == Project.id).join(
            ProjectBaseline,
            ProjectBaseline.id == Project.current_baseline_id
        ).filter(
            ProjectBaseline.estimation_data["projectType"].astext == project_type
        )

    if region:
        query = query.filter(Project.region == region)

    quotations = query.order_by(Quotation.total_price).limit(limit).all()

    return [
        {
            "id": q.id,
            "project_id": q.project_id,
            "quotation_code": q.quotation_code,
            "total_price": float(q.total_price) if q.total_price else 0,
            "subtotal": float(q.subtotal) if q.subtotal else 0,
            "margin_percentage": float(q.margin_percentage) if q.margin_percentage else 0,
            "gross_margin": float(q.gross_margin) if q.gross_margin else 0,
            "currency": q.currency,
            "created_at": q.created_at.isoformat() if q.created_at else None,
        }
        for q in quotations
    ]


@router.post("/compare", response_model=dict)
def compare_project_to_benchmarks(
    request: BenchmarkComparison,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Compare a project against benchmark data.

    Returns cost distribution, percentiles, and outliers.
    """
    # Get project
    project = db.query(Project).filter(Project.id == request.project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Get baseline for comparison
    baseline = None
    if request.baseline_id:
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == request.baseline_id
        ).first()
    elif project.current_baseline_id:
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == project.current_baseline_id
        ).first()

    if not baseline:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No baseline available for comparison"
        )

    # Get comparable baselines
    project_type = (baseline.estimation_data or {}).get("projectType")
    comparable_baselines = db.query(ProjectBaseline).filter(
        and_(
            ProjectBaseline.approval_stage == "approved",
            ProjectBaseline.id != baseline.id,
            ProjectBaseline.estimation_data["projectType"].astext == project_type
        )
    ).all()

    # Calculate statistics
    costs = [float(b.estimated_total_cost) for b in comparable_baselines if b.estimated_total_cost]
    costs.append(float(baseline.estimated_total_cost) if baseline.estimated_total_cost else 0)

    if len(costs) < 2:
        return {
            "project_id": request.project_id,
            "message": "Not enough comparable baselines for analysis",
            "comparable_count": len(comparable_baselines),
        }

    costs.sort()
    n = len(costs)
    project_cost = float(baseline.estimated_total_cost) if baseline.estimated_total_cost else 0

    # Calculate percentiles
    percentiles = {
        "p25": costs[int(n * 0.25)] if n > 4 else costs[0],
        "p50": costs[int(n * 0.5)] if n > 2 else costs[0],
        "p75": costs[int(n * 0.75)] if n > 4 else costs[-1],
        "p90": costs[int(n * 0.9)] if n > 10 else costs[-1],
    }

    # Find project percentile
    project_percentile = None
    for i, cost in enumerate(costs):
        if cost >= project_cost:
            project_percentile = (i / n) * 100
            break

    return {
        "project_id": request.project_id,
        "baseline_id": baseline.id,
        "project_cost": project_cost,
        "comparable_count": len(comparable_baselines),
        "statistics": {
            "min": costs[0],
            "max": costs[-1],
            "mean": sum(costs) / n,
            "median": percentiles["p50"],
        },
        "percentiles": percentiles,
        "project_percentile": project_percentile,
        "position": {
            "index": costs.index(project_cost) if project_cost in costs else None,
            "total": n,
        },
    }


@router.get("/statistics/cost-by-type", response_model=List[dict])
def get_cost_statistics_by_type(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get cost statistics grouped by project type."""
    baselines = db.query(ProjectBaseline).filter(
        ProjectBaseline.approval_stage == "approved",
        ProjectBaseline.estimation_data.isnot(None)
    ).all()

    stats = {}
    for b in baselines:
        project_type = (b.estimation_data or {}).get("projectType", "unknown")
        cost = float(b.estimated_total_cost) if b.estimated_total_cost else 0

        if project_type not in stats:
            stats[project_type] = {
                "project_type": project_type,
                "count": 0,
                "total_cost": 0,
                "costs": [],
            }

        stats[project_type]["count"] += 1
        stats[project_type]["total_cost"] += cost
        stats[project_type]["costs"].append(cost)

    result = []
    for project_type, data in stats.items():
        costs = sorted(data["costs"])
        n = len(costs)

        result.append({
            "project_type": project_type,
            "count": n,
            "min_cost": costs[0] if n > 0 else 0,
            "max_cost": costs[-1] if n > 0 else 0,
            "avg_cost": data["total_cost"] / n if n > 0 else 0,
            "median_cost": costs[n // 2] if n > 0 else 0,
        })

    return sorted(result, key=lambda x: x["avg_cost"], reverse=True)


@router.get("/statistics/volume-vs-cost", response_model=List[dict])
def get_volume_vs_cost_analysis(
    project_type: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Analyze relationship between volume metrics and cost."""
    query = db.query(ProjectBaseline).filter(
        ProjectBaseline.approval_stage == "approved"
    )

    baselines = query.limit(limit * 2).all()

    result = []
    for b in baselines:
        estimation_data = b.estimation_data or {}
        volume_metrics = estimation_data.get("volumeMetrics", {})

        result.append({
            "baseline_id": b.id,
            "project_id": b.project_id,
            "project_type": estimation_data.get("projectType"),
            "estimated_cost": float(b.estimated_total_cost) if b.estimated_total_cost else 0,
            "estimated_weeks": b.estimated_duration_weeks,
            "cards": volume_metrics.get("cards"),
            "countries": volume_metrics.get("countries"),
            "transactions": volume_metrics.get("transactions"),
        })

    return result


@router.post("/save", response_model=dict, status_code=status.HTTP_201_CREATED)
def save_benchmark(
    project_id: int,
    baseline_id: int,
    name: str,
    description: Optional[str] = None,
    tags: Optional[List[str]] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Save a project/baseline as a benchmark reference."""
    # Check if project and baseline exist
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    baseline = db.query(ProjectBaseline).filter(
        and_(
            ProjectBaseline.id == baseline_id,
            ProjectBaseline.project_id == project_id
        )
    ).first()
    if not baseline:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Baseline not found")

    # Check if already saved as benchmark
    existing = db.query(ProjectBenchmark).filter(
        ProjectBenchmark.baseline_id == baseline_id
    ).first()

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This baseline is already saved as a benchmark"
        )

    benchmark = ProjectBenchmark(
        source_project_id=project_id,
        baseline_id=baseline_id,
        name=name,
        description_text=description,
        tags=tags or [],
        created_by=current_user.id,
    )

    db.add(benchmark)
    db.commit()
    db.refresh(benchmark)

    return {
        "id": benchmark.id,
        "name": benchmark.name,
        "created_at": benchmark.created_at.isoformat() if benchmark.created_at else None,
    }


@router.get("/saved", response_model=List[dict])
def get_saved_benchmarks(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get saved benchmark references."""
    benchmarks = db.query(ProjectBenchmark).order_by(
        ProjectBenchmark.created_at.desc()
    ).limit(limit).all()

    result = []
    for b in benchmarks:
        baseline = db.query(ProjectBaseline).filter(
            ProjectBaseline.id == b.baseline_id
        ).first()

        result.append({
            "id": b.id,
            "name": b.name,
            "description": b.description_text,
            "tags": b.tags,
            "baseline_id": b.baseline_id,
            "project_id": b.source_project_id,
            "estimated_cost": float(baseline.estimated_total_cost) if baseline and baseline.estimated_total_cost else 0,
            "created_at": b.created_at.isoformat() if b.created_at else None,
        })

    return result


@router.delete("/saved/{benchmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_benchmark(
    benchmark_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Delete a saved benchmark reference."""
    benchmark = db.query(ProjectBenchmark).filter(
        ProjectBenchmark.id == benchmark_id
    ).first()

    if not benchmark:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Benchmark not found")

    db.delete(benchmark)
    db.commit()
