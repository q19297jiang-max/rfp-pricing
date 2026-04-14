"""Dashboard API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission, normalize_role
from ..models import User, Project, Quotation, ProjectStatusEnum, QuotationStatusEnum
from ..schemas import DashboardStats

router = APIRouter()


@router.get(
    "/stats",
    response_model=DashboardStats,
    responses={
        200: {
            "description": "Dashboard statistics for the authenticated user",
        },
        401: {"description": "Unauthorized"},
        403: {"description": "Insufficient permissions"},
    },
)
async def get_dashboard_stats(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get dashboard statistics.
    
    Returns aggregated metrics for user's projects:
    - **active_projects**: Count of projects in draft, under_review, or submitted status
    - **pending_quotations**: Count of quotations in draft or approved status
    - **win_rate**: Percentage of completed projects that were won
    - **total_quotation_value**: Sum of approved and sent quotation totals
    
    For non-admin users, only their owned or assigned projects are counted.
    """
    current_user = db.query(User).filter(User.id == current_user_id).first()
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized",
        )

    current_user_role = normalize_role(current_user.role)

    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    # Roles with full visibility across all projects (not scoped to owner/assignee)
    full_visibility_roles = {"admin", "bank_admin"}

    # Base query for projects with user filtering
    projects_query = db.query(Project)

    if current_user_role not in full_visibility_roles:
        projects_query = projects_query.filter(
            (Project.owner_id == current_user_id) |
            (Project.assigned_to == current_user_id)
        )

    # Active projects: count of projects with status in ['draft', 'under_review', 'submitted']
    active_statuses = [
        ProjectStatusEnum.DRAFT,
        ProjectStatusEnum.UNDER_REVIEW,
        ProjectStatusEnum.SUBMITTED,
    ]
    active_projects = projects_query.filter(
        Project.status.in_(active_statuses)
    ).filter(Project.status != ProjectStatusEnum.ARCHIVED).count()

    # For quotations and win rate, we need to get all relevant project IDs first
    if current_user_role in full_visibility_roles:
        relevant_project_ids = None  # No filtering needed
    else:
        # Get project IDs owned or assigned to the user
        relevant_projects = projects_query.all()
        relevant_project_ids = [p.id for p in relevant_projects]

    # Pending quotations: count of quotations with status in ['draft', 'approved']
    quotations_query = db.query(Quotation)

    if relevant_project_ids is not None:
        quotations_query = quotations_query.filter(
            Quotation.project_id.in_(relevant_project_ids)
        )

    pending_quotation_statuses = [
        QuotationStatusEnum.DRAFT,
        QuotationStatusEnum.APPROVED,
    ]
    pending_quotations = quotations_query.filter(
        Quotation.status.in_(pending_quotation_statuses)
    ).count()

    # Win rate: (won_projects / completed_projects) * 100
    # where completed = won + lost
    completed_query = db.query(Project)
    if relevant_project_ids is not None:
        completed_query = completed_query.filter(Project.id.in_(relevant_project_ids))

    won_count = completed_query.filter(Project.status == ProjectStatusEnum.WON).count()
    lost_count = completed_query.filter(Project.status == ProjectStatusEnum.LOST).count()
    completed_count = won_count + lost_count

    if completed_count > 0:
        win_rate = (won_count / completed_count) * 100
    else:
        win_rate = 0.0

    # Total quotation value: sum of total_price from quotations with status in ['approved', 'sent']
    approved_sent_statuses = [
        QuotationStatusEnum.APPROVED,
        QuotationStatusEnum.SENT,
    ]

    total_value_query = db.query(Quotation)
    if relevant_project_ids is not None:
        total_value_query = total_value_query.filter(
            Quotation.project_id.in_(relevant_project_ids)
        )

    from sqlalchemy import func
    total_quotation_value = total_value_query.filter(
        Quotation.status.in_(approved_sent_statuses)
    ).with_entities(
        func.coalesce(func.sum(Quotation.total_price), 0)
    ).scalar()

    # Convert Decimal to float for JSON serialization
    if total_quotation_value is not None:
        total_quotation_value = float(total_quotation_value)
    else:
        total_quotation_value = 0.0

    return DashboardStats(
        active_projects=active_projects,
        pending_quotations=pending_quotations,
        win_rate=round(win_rate, 2),
        total_quotation_value=round(total_quotation_value, 2),
    )
