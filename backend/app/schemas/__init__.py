"""Pydantic schemas for request/response validation."""
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from typing import Optional, List
from datetime import datetime
from decimal import Decimal

# Import dashboard schemas
from .dashboard import DashboardStats


# --- User Schemas ---

class UserBase(BaseModel):
    """Base user schema."""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    role: str = "sales"


class UserCreate(UserBase):
    """User creation schema."""
    password: str = Field(..., min_length=8)


class UserUpdate(BaseModel):
    """User update schema."""
    email: Optional[EmailStr] = None
    role: Optional[str] = None
    is_active: Optional[bool] = None


class UserResponse(UserBase):
    """User response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_active: bool
    created_at: datetime


class UserLogin(BaseModel):
    """User login schema."""
    username: str
    password: str


class TokenResponse(BaseModel):
    """Token response schema."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# --- Pricing Catalog Schemas ---

class PricingCategoryBase(BaseModel):
    """Base pricing category schema."""
    name: str = Field(..., max_length=100)
    description: Optional[str] = None
    parent_id: Optional[int] = None
    level: int = 0


class PricingCategoryCreate(PricingCategoryBase):
    """Pricing category creation schema."""
    pass


class PricingCategoryResponse(PricingCategoryBase):
    """Pricing category response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    children: List['PricingCategoryResponse'] = []
    pricing_items: List['PricingItemResponse'] = []


class PricingItemBase(BaseModel):
    """Base pricing item schema."""
    category_id: int
    sku: Optional[str] = None
    name: str = Field(..., max_length=200)
    description: Optional[str] = None
    vendor: Optional[str] = None
    price: Decimal = Field(..., ge=0)
    currency: str = "USD"
    region: Optional[str] = None
    cost_type: str = Field(..., pattern="^(hardware|software|cloud|man_day)$")
    unit: str = "each"
    effective_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    is_active: bool = True


class PricingItemCreate(PricingItemBase):
    """Pricing item creation schema."""
    pass


class PricingItemUpdate(BaseModel):
    """Pricing item update schema."""
    category_id: Optional[int] = None
    sku: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    vendor: Optional[str] = None
    price: Optional[Decimal] = None
    currency: Optional[str] = None
    region: Optional[str] = None
    cost_type: Optional[str] = Field(default=None, pattern="^(hardware|software|cloud|man_day)$")
    unit: Optional[str] = None
    effective_date: Optional[datetime] = None
    expiry_date: Optional[datetime] = None
    is_active: Optional[bool] = None


class PricingItemResponse(PricingItemBase):
    """Pricing item response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None


# --- Margin Rule Schemas ---

class MarginRuleBase(BaseModel):
    """Base margin rule schema."""
    rule_name: str = Field(..., max_length=100)
    description: Optional[str] = None
    priority: int = 0
    conditions: Optional[dict] = None
    action: Optional[dict] = None
    is_active: bool = True
    status: str = "draft"


class MarginRuleCreate(MarginRuleBase):
    """Margin rule creation schema."""
    active_from: Optional[datetime] = None
    active_until: Optional[datetime] = None


class MarginRuleUpdate(BaseModel):
    """Margin rule update schema."""
    rule_name: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[int] = None
    conditions: Optional[dict] = None
    action: Optional[dict] = None
    is_active: Optional[bool] = None
    active_from: Optional[datetime] = None
    active_until: Optional[datetime] = None


class MarginRuleResponse(MarginRuleBase):
    """Margin rule response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_code: Optional[str] = None
    reviewed_by: Optional[int] = None
    reviewed_at: Optional[datetime] = None
    released_by: Optional[int] = None
    released_at: Optional[datetime] = None
    active_from: datetime
    active_until: Optional[datetime] = None
    created_at: datetime
    updated_at: Optional[datetime] = None


class MarginRuleApplicationResponse(BaseModel):
    """Applied margin rule response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    project_id: int
    quotation_id: int
    applied_by: int
    previous_margin_percentage: Optional[Decimal] = None
    applied_margin_percentage: Decimal
    projected_revenue: Decimal
    projected_cogs: Decimal
    projected_profit: Decimal
    applied_at: datetime


class MarginRuleBindingCreate(BaseModel):
    """Margin rule binding creation schema."""
    priority_override: Optional[int] = None
    is_enabled: bool = True
    active_from: Optional[datetime] = None
    active_until: Optional[datetime] = None


class MarginRuleBindingResponse(BaseModel):
    """Margin rule binding response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    rule_id: int
    target_type: str
    target_id: Optional[int] = None
    priority_override: Optional[int] = None
    is_enabled: bool
    active_from: datetime
    active_until: Optional[datetime] = None
    created_by: int
    created_at: datetime
    updated_at: Optional[datetime] = None


# --- Project Schemas ---

class ProjectBase(BaseModel):
    """Base project schema."""
    name: str = Field(..., max_length=200)
    customer_name: str = Field(..., max_length=200)
    region: Optional[str] = None
    opportunity_type: Optional[str] = None
    rfp_pricing_model: str = Field(default="managed_service", pattern="^(license|managed_service)$")
    card_volume_forecast_5y: Decimal = Field(default=Decimal("0"), ge=0)
    card_volume_forecast_10y: Decimal = Field(default=Decimal("0"), ge=0)
    transaction_volume_forecast_5y: Decimal = Field(default=Decimal("0"), ge=0)
    transaction_volume_forecast_10y: Decimal = Field(default=Decimal("0"), ge=0)
    status: str = "draft"
    assigned_to: Optional[int] = None
    deadline: Optional[datetime] = None


class ProjectCreate(ProjectBase):
    """Project creation schema."""
    pass


class ProjectUpdate(BaseModel):
    """Project update schema."""
    name: Optional[str] = None
    customer_name: Optional[str] = None
    region: Optional[str] = None
    opportunity_type: Optional[str] = None
    rfp_pricing_model: Optional[str] = Field(default=None, pattern="^(license|managed_service)$")
    card_volume_forecast_5y: Optional[Decimal] = Field(default=None, ge=0)
    card_volume_forecast_10y: Optional[Decimal] = Field(default=None, ge=0)
    transaction_volume_forecast_5y: Optional[Decimal] = Field(default=None, ge=0)
    transaction_volume_forecast_10y: Optional[Decimal] = Field(default=None, ge=0)
    status: Optional[str] = None
    assigned_to: Optional[int] = None
    deadline: Optional[datetime] = None


class ProjectResponse(ProjectBase):
    """Project response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_code: Optional[str] = None
    owner_id: int
    # Override rfp_pricing_model to accept any stored value (DB may contain
    # legacy values like 'transactional' that predate the current enum set)
    rfp_pricing_model: str = "managed_service"
    # Dual-portal fields
    side: str = "bank"
    rfp_project_id: Optional[int] = None
    vendor_user_id: Optional[int] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    # Workflow state fields — used by dashboard + project list stage calculation
    rfp_status: Optional[str] = None
    workflow_state: Optional[str] = None
    # Latest baseline approval stage — primary signal for stage 3/4 detection
    # Values: 'technical' | 'executive' | 'approved' | 'rejected' | 'changes_requested' | None
    baseline_stage: Optional[str] = None


# --- Document Schemas ---

class DocumentBase(BaseModel):
    """Base document schema."""
    filename: str
    file_type: str


class DocumentCreate(DocumentBase):
    """Document creation schema."""
    file_size: Optional[int] = None


class DocumentResponse(DocumentBase):
    """Document response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    file_size: Optional[int]
    uploaded_at: datetime
    parsed_at: Optional[datetime] = None
    parse_status: str
    parse_error: Optional[str] = None
    extracted_data: Optional[dict] = None


# --- Quotation Schemas ---

class QuotationLineItemBase(BaseModel):
    """Base quotation line item schema."""
    name: str = Field(..., max_length=200)
    description: Optional[str] = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0)
    unit_price: Decimal = Field(..., ge=0)
    category: Optional[str] = None
    cost_type: str = Field(..., pattern="^(hardware|software|cloud|man_day)$")
    pricing_item_id: Optional[int] = None


class QuotationLineItemCreate(QuotationLineItemBase):
    """Quotation line item creation schema."""
    pass


class QuotationLineItemResponse(QuotationLineItemBase):
    """Quotation line item response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    sku: Optional[str] = None
    line_total: Decimal
    created_at: datetime


class QuotationBase(BaseModel):
    """Base quotation schema."""
    otc_factor: Decimal = Field(default=Decimal("1.0"), ge=0)
    mrc_factor: Decimal = Field(default=Decimal("0.1"), ge=0)
    otc_amount: Decimal = Field(default=Decimal("0"), ge=0)
    mrc_amount: Decimal = Field(default=Decimal("0"), ge=0)
    contract_duration_years: int = Field(default=5, ge=1)
    discount_percentage: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    margin_percentage: Optional[Decimal] = None


class QuotationCreate(QuotationBase):
    """Quotation creation schema."""
    project_id: int
    currency: str = "USD"
    line_items: List[QuotationLineItemCreate] = []


class QuotationUpdate(BaseModel):
    """Quotation update schema."""
    otc_factor: Optional[Decimal] = Field(default=None, ge=0)
    mrc_factor: Optional[Decimal] = Field(default=None, ge=0)
    otc_amount: Optional[Decimal] = Field(default=None, ge=0)
    mrc_amount: Optional[Decimal] = Field(default=None, ge=0)
    contract_duration_years: Optional[int] = Field(default=None, ge=1)
    discount_percentage: Optional[Decimal] = None
    margin_percentage: Optional[Decimal] = None
    status: Optional[str] = None


class QuotationResponse(QuotationBase):
    """Quotation response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    quotation_code: Optional[str] = None
    project_id: int
    version_number: int
    subtotal: Decimal
    price_before_discount: Decimal
    gross_margin: Optional[Decimal] = None
    total_price: Decimal
    baseline_source: Optional[str] = None
    baseline_sample_size: int = 0
    currency: str
    status: str
    created_by: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    sent_at: Optional[datetime] = None
    applied_margin_rule_id: Optional[int] = None
    applied_margin_rule_name: Optional[str] = None
    applied_margin_rule_applied_at: Optional[datetime] = None
    line_items: List[QuotationLineItemResponse] = []


class ResourceSizingAssumptionsBase(BaseModel):
    """Admin-configurable assumptions used for forecast-to-resource sizing."""
    otc_per_card_factor: Decimal = Field(default=Decimal("1"), gt=0)
    mrc_per_transaction_factor: Decimal = Field(default=Decimal("1"), gt=0)


class ResourceSizingAssumptionsUpdate(ResourceSizingAssumptionsBase):
    """Update payload for resource sizing assumptions."""
    pass


class ResourceSizingAssumptionsResponse(ResourceSizingAssumptionsBase):
    """Response payload for effective resource sizing assumptions."""
    source: str = "default"


# --- Financial Metrics Schemas ---

class FinancialMetricsBase(BaseModel):
    """Base financial metrics schema."""
    revenue: Decimal = Field(default=Decimal("0"), ge=0)
    cogs: Decimal = Field(default=Decimal("0"), ge=0)
    gross_margin: Decimal = Field(default=Decimal("0"))
    win_probability: Optional[Decimal] = Field(None, ge=0, le=100)


class FinancialMetricsCreate(FinancialMetricsBase):
    """Financial metrics creation schema."""
    project_id: Optional[int] = None
    quotation_id: Optional[int] = None


class FinancialMetricsResponse(FinancialMetricsBase):
    """Financial metrics response schema."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: Optional[int]
    quotation_id: Optional[int]
    gross_margin_percentage: Decimal
    created_at: datetime
    updated_at: Optional[datetime] = None


# Update forward references
PricingCategoryResponse.model_rebuild()
PricingCategoryResponse.model_rebuild()
