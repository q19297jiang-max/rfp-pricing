"""Dashboard statistics schemas."""
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional
from decimal import Decimal


class DashboardStats(BaseModel):
    """Dashboard statistics summary schema."""
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "active_projects": 42,
                "pending_quotations": 8,
                "win_rate": 67.5,
                "total_quotation_value": 1250000.00,
            }
        }
    )

    active_projects: int = Field(..., ge=0, description="Number of active projects")
    pending_quotations: int = Field(..., ge=0, description="Number of quotations pending review")
    win_rate: float = Field(..., ge=0, le=100, description="Win rate percentage")
    total_quotation_value: float = Field(..., ge=0, description="Total value of all quotations")
