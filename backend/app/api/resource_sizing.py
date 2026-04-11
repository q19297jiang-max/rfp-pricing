"""Resource sizing assumptions API endpoints."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import Permission, get_current_user_id, has_permission, normalize_role
from ..models import User
from ..schemas import ResourceSizingAssumptionsResponse, ResourceSizingAssumptionsUpdate
from ..services.resource_sizing import (
    get_resource_sizing_assumptions,
    update_resource_sizing_assumptions,
)

router = APIRouter()


@router.get("/assumptions", response_model=ResourceSizingAssumptionsResponse)
async def get_assumptions(
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Get effective resource sizing assumptions used by quotation generation."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)
    if not has_permission(current_user_role, Permission.READ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )

    result = get_resource_sizing_assumptions(db)
    return {
        **result["values"],
        "source": result["source"],
    }


@router.put("/assumptions", response_model=ResourceSizingAssumptionsResponse)
async def update_assumptions(
    payload: ResourceSizingAssumptionsUpdate,
    current_user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    """Update resource sizing assumptions (admin only)."""
    current_user = db.query(User).filter(User.id == current_user_id).first()
    current_user_role = normalize_role(current_user.role)

    if current_user_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins can update resource sizing assumptions",
        )

    try:
        updated_values = update_resource_sizing_assumptions(
            db,
            payload.model_dump(),
            updated_by=current_user_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return {
        **updated_values,
        "source": "configured",
    }
