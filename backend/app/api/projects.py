"""Projects API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
from datetime import datetime
import re
from ..core.database import get_db
from ..core.security import get_current_user_id, Permission, has_permission, normalize_role
from ..models import User, Project, Document, ProjectStatusEnum
from ..models.bank_side import ProjectBaseline
from ..schemas import ProjectCreate, ProjectUpdate, ProjectResponse, DocumentResponse

router = APIRouter()

# allowed status transitions to enforce workflow rules
ALLOWED_STATUS_TRANSITIONS = {
    ProjectStatusEnum.DRAFT: {ProjectStatusEnum.UNDER_REVIEW},
    ProjectStatusEnum.UNDER_REVIEW: {ProjectStatusEnum.SUBMITTED},
    ProjectStatusEnum.SUBMITTED: {ProjectStatusEnum.WON, ProjectStatusEnum.LOST},
    ProjectStatusEnum.WON: {ProjectStatusEnum.ARCHIVED},
    ProjectStatusEnum.LOST: {ProjectStatusEnum.ARCHIVED},
    # Unarchive can restore to original terminal state
    ProjectStatusEnum.ARCHIVED: {ProjectStatusEnum.WON, ProjectStatusEnum.LOST},
}

def _generate_customer_abbreviation(customer_name: str) -> str:
    """Generate a customer abbreviation from the customer name.

    Extracts alphanumeric characters, converts to uppercase, and limits to 3-5 characters.
    Examples:
        "United Overseas Bank" -> "UOB"
        "DBS Bank" -> "DBS"
        "SingTel" -> "SING"
        "OCBC" -> "OCBC"
    """
    # Extract alphanumeric characters only
    cleaned = re.sub(r'[^A-Za-z0-9]', '', customer_name)
    if not cleaned:
        return "UNK"  # Unknown

    # Convert to uppercase
    cleaned = cleaned.upper()

    # For long names, try to get meaningful abbreviation
    # If name has spaces, take first letter of each word (up to 4 words)
    words = customer_name.split()
    if len(words) > 1 and len(words) <= 4:
        abbreviation = ''.join([w[0].upper() for w in words if w])
        if len(abbreviation) >= 3:
            return abbreviation[:5]

    # Otherwise, take first 3-5 characters
    return cleaned[:5] if len(cleaned) >= 3 else cleaned.ljust(3, 'X')[:3]


def _generate_project_code(db: Session, customer_name: str) -> str:
    """Generate a unique project code in format: PRJ-CUSTOMER-YEAR-NO

    Examples:
        PRJ-UOB-2024-001
        PRJ-DBS-2024-002
        PRJ-SING-2025-001
    """
    # Get current year
    current_year = datetime.now().year

    # Generate customer abbreviation
    customer_abbr = _generate_customer_abbreviation(customer_name)

    # Find the next sequence number for this customer-year combination
    # Pattern: PRJ-{CUSTOMER}-{YEAR}-%
    pattern = f"PRJ-{customer_abbr}-{current_year}-%"

    # Query for existing project codes with this pattern
    from sqlalchemy import func, cast, String
    last_project = db.query(Project).filter(
        Project.project_code.like(pattern)
    ).order_by(Project.project_code.desc()).first()

    # Extract and increment sequence number
    if last_project and last_project.project_code:
        # Extract the sequence number from the last project code
        # Format: PRJ-CUSTOMER-YEAR-XXX
        parts = last_project.project_code.split('-')
        if len(parts) == 4 and parts[-1].isdigit():
            last_seq = int(parts[-1])
            next_seq = last_seq + 1
        else:
            next_seq = 1
    else:
        next_seq = 1

    # Format: PRJ-CUSTOMER-YEAR-XXX (3-digit sequence)
    return f"PRJ-{customer_abbr}-{current_year}-{next_seq:03d}"


def _normalize_project_status(value) -> ProjectStatusEnum:
    """Normalize project status from enum/string representations."""
    if isinstance(value, ProjectStatusEnum):
        return value

    text = str(value).strip()
    if text.startswith("ProjectStatusEnum."):
        text = text.split(".")[-1]

    try:
        return ProjectStatusEnum(text.lower())
    except ValueError:
        try:
            return ProjectStatusEnum[text.upper()]
        except (KeyError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid project status: {value}",
            ) from exc



@router.get("/", response_model=List[ProjectResponse])
async def get_projects(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
    status: str = Query(None),
    customer_name: str = Query(None),
    show_archived: bool = Query(False, description="Include archived projects in results"),
    side: str = Query(None, description="Filter by portal side: 'bank' or 'vendor'"),
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all projects, sorted by creation date (newest first).

    By default, archived projects are excluded. Use show_archived=true to include them.
    Use side=bank to get bank-originated projects, side=vendor for vendor copies.
    """
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    query = db.query(Project)

    # Filter out archived projects unless explicitly requested
    if not show_archived:
        query = query.filter(Project.status != ProjectStatusEnum.ARCHIVED)

    if status:
        query = query.filter(Project.status == status)
    if customer_name:
        query = query.filter(Project.customer_name.ilike(f"%{customer_name}%"))
    if side:
        query = query.filter(Project.side == side)

    if current_user_role != "admin":
        query = query.filter(
            (Project.owner_id == current_user_id) |
            (Project.assigned_to == current_user_id) |
            (Project.vendor_user_id == current_user_id)
        )

    # Sort by created_at DESC (newest first)
    projects = query.order_by(Project.created_at.desc()).offset(skip).limit(limit).all()

    # Inject baseline_stage: approval_stage of the latest baseline per project
    if projects:
        project_ids = [p.id for p in projects]
        from sqlalchemy import func as sqlfunc
        # Subquery: latest baseline id per project
        latest_baseline_sq = (
            db.query(
                ProjectBaseline.project_id,
                sqlfunc.max(ProjectBaseline.id).label("max_id"),
            )
            .filter(ProjectBaseline.project_id.in_(project_ids))
            .group_by(ProjectBaseline.project_id)
            .subquery()
        )
        latest_baselines = (
            db.query(ProjectBaseline.project_id, ProjectBaseline.approval_stage)
            .join(latest_baseline_sq, ProjectBaseline.id == latest_baseline_sq.c.max_id)
            .all()
        )
        baseline_stage_map = {row.project_id: row.approval_stage for row in latest_baselines}
    else:
        baseline_stage_map = {}

    # Build response dicts with the extra computed field
    result = []
    for p in projects:
        d = ProjectResponse.model_validate(p).model_dump()
        d['baseline_stage'] = baseline_stage_map.get(p.id)
        result.append(d)
    return result

@router.post("/", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    project_data: ProjectCreate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Create a new project with auto-generated project code in format: PRJ-CUSTOMER-YEAR-NO."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    # Generate project code using the new format
    project_code = _generate_project_code(db, project_data.customer_name)

    db_project = Project(
        **project_data.model_dump(),
        project_code=project_code,
        owner_id=current_user_id,
    )
    db.add(db_project)
    db.commit()
    db.refresh(db_project)
    return db_project


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get project by ID."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if (
            project.owner_id != current_user_id
            and project.assigned_to != current_user_id
            and project.vendor_user_id != current_user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    # Inject baseline_stage: approval_stage of the latest baseline
    latest_baseline = (
        db.query(ProjectBaseline)
        .filter(ProjectBaseline.project_id == project_id)
        .order_by(ProjectBaseline.id.desc())
        .first()
    )
    d = ProjectResponse.model_validate(project).model_dump()
    d['baseline_stage'] = latest_baseline.approval_stage if latest_baseline else None
    return d


@router.put("/{project_id}", response_model=ProjectResponse)
async def update_project(
    project_id: int,
    project_data: ProjectUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update project."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if (
            project.owner_id != current_user_id
            and project.assigned_to != current_user_id
            and project.vendor_user_id != current_user_id
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    update_data = project_data.model_dump(exclude_unset=True)

    current_status = _normalize_project_status(project.status)

    # submitted projects are immutable except for status transition to terminal outcomes
    if current_status == ProjectStatusEnum.SUBMITTED:
        non_status_changed_fields = [
            field
            for field, value in update_data.items()
            if field != "status" and getattr(project, field) != value
        ]
        if non_status_changed_fields:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Submitted projects cannot be modified except status",
            )

        changed_fields = [
            field
            for field, value in update_data.items()
            if field == "status"
            if getattr(project, field) != value
        ]
        if changed_fields:
            new_status = _normalize_project_status(update_data["status"])
            allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
            if new_status not in allowed:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid status transition from {current_status.value} to {new_status.value}",
                )

    # status workflow guard
    if "status" in update_data:
        new_status = _normalize_project_status(update_data["status"])
        if new_status != current_status:
            allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
            if new_status not in allowed:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid status transition from {current_status.value} to {new_status.value}",
                )

    for field, value in update_data.items():
        setattr(project, field, value)

    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete project."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    can_delete = has_permission(current_user_role, Permission.DELETE)
    can_write = has_permission(current_user_role, Permission.WRITE)
    if not (can_delete or can_write):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if project.owner_id != current_user_id and project.assigned_to != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    if project.status != ProjectStatusEnum.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only draft projects can be deleted",
        )

    db.delete(project)
    db.commit()


@router.get("/{project_id}/documents", response_model=List[DocumentResponse])
async def get_project_documents(
    project_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get all documents for a project."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if project.owner_id != current_user_id and project.assigned_to != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    return db.query(Document).filter(Document.project_id == project_id).all()


@router.delete("/{project_id}/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    project_id: int,
    document_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Delete a document."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.DELETE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    document = db.query(Document).filter(
        Document.id == document_id,
        Document.project_id == project_id
    ).first()
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if current_user_role != "admin":
        if project.owner_id != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    db.delete(document)
    db.commit()


@router.post("/{project_id}/archive", response_model=ProjectResponse)
async def archive_project(
    project_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Archive a project.
    
    Archived projects are hidden from the main dashboard but can be retrieved
    by using the show_archived=true parameter.
    """
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if project.owner_id != current_user_id and project.assigned_to != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    # Check if status transition is allowed
    current_status = _normalize_project_status(project.status)
    allowed = ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
    if ProjectStatusEnum.ARCHIVED not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot archive project with status '{current_status.value}'",
        )

    project.pre_archive_status = project.status.value if hasattr(project.status, 'value') else str(project.status)
    project.status = ProjectStatusEnum.ARCHIVED
    db.commit()
    db.refresh(project)
    return project


@router.post("/{project_id}/unarchive", response_model=ProjectResponse)
async def unarchive_project(
    project_id: int,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Unarchive a project, restoring it to its pre-archive status.

    If the project was archived before the pre_archive_status field was added,
    it falls back to WON as a safe terminal state.
    """
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.WRITE):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )

    if current_user_role != "admin":
        if project.owner_id != current_user_id and project.assigned_to != current_user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not enough permissions",
            )

    if project.status != ProjectStatusEnum.ARCHIVED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only archived projects can be unarchived",
        )

    # Restore to the status prior to archiving (fall back to WON for legacy rows)
    restore_status_str = project.pre_archive_status or "won"
    try:
        project.status = ProjectStatusEnum(restore_status_str)
    except ValueError:
        project.status = ProjectStatusEnum.WON
    project.pre_archive_status = None
    db.commit()
    db.refresh(project)
    return project

