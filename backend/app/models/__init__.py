"""Database models."""
from sqlalchemy import Column, Integer, String, DateTime, Text, Numeric, ForeignKey, Enum, Boolean, JSON, UniqueConstraint
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..core.database import Base
import enum


class RoleEnum(str, enum.Enum):
    """User roles."""
    ADMIN = "admin"
    SALES = "sales"
    BANK_USER = "bank_user"
    BANK_EXECUTIVE = "bank_executive"
    FINANCE = "finance"
    ARCHITECT = "architect"
    BANK_ADMIN = "bank_admin"  # Full-workflow demo role: can approve at all stages


class ProjectStatusEnum(str, enum.Enum):
    """Project status."""
    DRAFT = "draft"
    UNDER_REVIEW = "under_review"
    SUBMITTED = "submitted"
    WON = "won"
    LOST = "lost"
    ARCHIVED = "archived"


class QuotationStatusEnum(str, enum.Enum):
    """Quotation status."""
    DRAFT = "draft"
    APPROVED = "approved"
    SENT = "sent"


class CostTypeEnum(str, enum.Enum):
    """Cost types."""
    HARDWARE = "hardware"
    SOFTWARE = "software"
    CLOUD = "cloud"
    MAN_DAY = "man_day"


class MarginRuleStatusEnum(str, enum.Enum):
    """Margin rule lifecycle status."""
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    RELEASED = "released"
    ARCHIVED = "archived"


class MarginRuleTargetTypeEnum(str, enum.Enum):
    """Margin rule binding target scope."""
    GLOBAL = "global"
    PROJECT = "project"
    QUOTATION = "quotation"


class User(Base):
    """User model."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum(RoleEnum), default=RoleEnum.SALES, nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    projects = relationship("Project", foreign_keys="Project.owner_id", back_populates="owner")
    quotations = relationship("Quotation", back_populates="created_by_user")


class PricingCategory(Base):
    """Pricing category model."""
    __tablename__ = "pricing_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, index=True)
    description = Column(Text)
    parent_id = Column(Integer, ForeignKey("pricing_categories.id"), nullable=True)
    level = Column(Integer, default=0)  # 0 = root, 1 = subcategory, 2 = component, 3 = SKU
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    parent = relationship("PricingCategory", remote_side=[id], back_populates="children")
    children = relationship("PricingCategory", back_populates="parent")
    pricing_items = relationship("PricingItem", back_populates="category")


class PricingItem(Base):
    """Pricing item (SKU) model."""
    __tablename__ = "pricing_items"

    id = Column(Integer, primary_key=True, index=True)
    category_id = Column(Integer, ForeignKey("pricing_categories.id"), nullable=False)
    sku = Column(String(100), unique=True, index=True)
    name = Column(String(200), nullable=False, index=True)
    description = Column(Text)
    vendor = Column(String(100))
    price = Column(Numeric(12, 2), nullable=False)
    currency = Column(String(3), default="USD")
    region = Column(String(50))
    cost_type = Column(Enum(CostTypeEnum), nullable=False)
    unit = Column(String(20), default="each")  # each, GB, hour, month, year
    effective_date = Column(DateTime(timezone=True), server_default=func.now())
    expiry_date = Column(DateTime(timezone=True), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    category = relationship("PricingCategory", back_populates="pricing_items")
    quotation_line_items = relationship("QuotationLineItem", back_populates="pricing_item")


class MarginRule(Base):
    """Margin rule model."""
    __tablename__ = "margin_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_code = Column(String(40), unique=True, index=True, nullable=True)
    rule_name = Column(String(100), unique=True, nullable=False)
    description = Column(Text)
    priority = Column(Integer, default=0)  # Higher priority rules applied first
    conditions = Column(JSON)  # {"category": "hardware", "customer_tier": "enterprise", "region": "SG"}
    action = Column(JSON)  # {"markup_percentage": 20} or {"discount_amount": 1000}
    status = Column(Enum(MarginRuleStatusEnum), default=MarginRuleStatusEnum.DRAFT, nullable=False)
    is_active = Column(Boolean, default=True)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    released_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    released_at = Column(DateTime(timezone=True), nullable=True)
    active_from = Column(DateTime(timezone=True), server_default=func.now())
    active_until = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    applications = relationship("MarginRuleApplication", back_populates="rule", cascade="all, delete-orphan")
    bindings = relationship("MarginRuleBinding", back_populates="rule", cascade="all, delete-orphan")


class MarginRuleBinding(Base):
    """Binding between a released rule and a target scope."""
    __tablename__ = "margin_rule_bindings"

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(Integer, ForeignKey("margin_rules.id"), nullable=False, index=True)
    target_type = Column(Enum(MarginRuleTargetTypeEnum), nullable=False, default=MarginRuleTargetTypeEnum.GLOBAL)
    target_id = Column(Integer, nullable=True, index=True)
    priority_override = Column(Integer, nullable=True)
    is_enabled = Column(Boolean, default=True)
    active_from = Column(DateTime(timezone=True), server_default=func.now())
    active_until = Column(DateTime(timezone=True), nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    rule = relationship("MarginRule", back_populates="bindings")
    creator = relationship("User", foreign_keys=[created_by])


class Project(Base):
    """Project/RFP model."""
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    project_code = Column(String(40), unique=True, index=True, nullable=True)
    name = Column(String(200), nullable=False)
    customer_name = Column(String(200), nullable=False, index=True)
    region = Column(String(50))
    opportunity_type = Column(String(50))
    rfp_pricing_model = Column(String(32), default="managed_service")
    card_volume_forecast_5y = Column(Numeric(18, 2), default=0)
    card_volume_forecast_10y = Column(Numeric(18, 2), default=0)
    transaction_volume_forecast_5y = Column(Numeric(18, 2), default=0)
    transaction_volume_forecast_10y = Column(Numeric(18, 2), default=0)
    status = Column(Enum(ProjectStatusEnum), default=ProjectStatusEnum.DRAFT)
    # Saves the status prior to archiving so it can be restored on unarchive
    pre_archive_status = Column(String(30), nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    deadline = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Bank-side fields (new)
    organization_type = Column(String(20), default="supplier")  # "bank" or "supplier"
    published_to_suppliers = Column(Boolean, default=False)
    rfp_deadline = Column(DateTime(timezone=True))

    # RFP workflow tracking fields
    rfp_questions_deadline = Column(DateTime(timezone=True))
    rfp_decision_date = Column(DateTime(timezone=True))
    rfp_budget_visibility = Column(String(20), default="hidden")  # 'exact', 'range', 'hidden'
    rfp_status = Column(String(30), default="draft")  # 'draft', 'published', 'closed'
    selected_vendor_id = Column(Integer, ForeignKey("users.id"))
    vendor_selection_date = Column(DateTime(timezone=True))
    vendor_selection_justification = Column(Text)

    current_baseline_id = Column(Integer, ForeignKey("project_baselines.id"))
    required_customizations = Column(JSON)
    target_budget = Column(Numeric(12, 2))
    risk_tolerance = Column(String(20))
    # Stores the workflow state for non-data-derivable states (e.g. estimation_in_progress)
    workflow_state = Column(String(50), nullable=True)

    # Dual-portal: "bank" (default) or "vendor"
    side = Column(String(10), default="bank", nullable=False, server_default="bank")
    # For vendor-side projects: FK back to the originating bank project
    rfp_project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    # For vendor-side projects: the vendor user who owns this project copy
    vendor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    # Relationships
    owner = relationship("User", foreign_keys=[owner_id], back_populates="projects")
    assignee = relationship("User", foreign_keys=[assigned_to])
    quotations = relationship("Quotation", back_populates="project", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="project", cascade="all, delete-orphan")
    financial_metrics = relationship("FinancialMetrics", back_populates="project", cascade="all, delete-orphan")
    baselines = relationship("ProjectBaseline", foreign_keys="ProjectBaseline.project_id", back_populates="project", cascade="all, delete-orphan")
    current_baseline = relationship("ProjectBaseline", foreign_keys=[current_baseline_id])
    selected_vendor = relationship("User", foreign_keys=[selected_vendor_id])
    vendor_user = relationship("User", foreign_keys=[vendor_user_id])
    rfp_project = relationship("Project", foreign_keys=[rfp_project_id], remote_side="Project.id")


class Document(Base):
    """Document model (RFPs, catalogs, etc.)."""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(50))  # pdf, docx, xlsx, txt
    file_size = Column(Integer)
    s3_key = Column(String(500), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    parsed_at = Column(DateTime(timezone=True), nullable=True)
    parse_status = Column(String(20), default="pending")  # pending, processing, completed, failed
    parse_error = Column(Text, nullable=True)
    extracted_data = Column(JSON, nullable=True)

    # Relationships
    project = relationship("Project", back_populates="documents")


class Quotation(Base):
    """Quotation model."""
    __tablename__ = "quotations"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_quotation_project_version"),
    )

    id = Column(Integer, primary_key=True, index=True)
    quotation_code = Column(String(60), unique=True, index=True, nullable=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    version_number = Column(Integer, default=1)
    otc_factor = Column(Numeric(10, 4), default=1.0)
    mrc_factor = Column(Numeric(10, 4), default=0.1)
    otc_amount = Column(Numeric(14, 2), default=0)
    mrc_amount = Column(Numeric(14, 2), default=0)
    contract_duration_years = Column(Integer, default=5)
    subtotal = Column(Numeric(14, 2), default=0)
    price_before_discount = Column(Numeric(14, 2), default=0)
    discount_percentage = Column(Numeric(5, 2), default=0)
    margin_percentage = Column(Numeric(5, 2), default=0)
    gross_margin = Column(Numeric(14, 2), default=0)
    total_price = Column(Numeric(14, 2), default=0)
    baseline_source = Column(String(64), default="manual")
    baseline_sample_size = Column(Integer, default=0)
    currency = Column(String(3), default="USD")
    status = Column(Enum(QuotationStatusEnum), default=QuotationStatusEnum.DRAFT)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    sent_at = Column(DateTime(timezone=True), nullable=True)

    # Bank-side assessment fields (new)
    assessment_status = Column(String(20), default="pending")
    vendor_assessment_id = Column(Integer, ForeignKey("vendor_proposal_assessments.id"))
    ai_analysis = Column(JSON)
    rank_position = Column(Integer)

    # Relationships
    project = relationship("Project", back_populates="quotations")
    created_by_user = relationship("User", foreign_keys=[created_by], back_populates="quotations")
    line_items = relationship("QuotationLineItem", back_populates="quotation", cascade="all, delete-orphan")
    financial_metrics = relationship("FinancialMetrics", back_populates="quotation")
    margin_rule_applications = relationship("MarginRuleApplication", back_populates="quotation", cascade="all, delete-orphan")
    assessments = relationship("VendorProposalAssessment", foreign_keys="VendorProposalAssessment.quotation_id", back_populates="quotation")
    vendor_assessment = relationship("VendorProposalAssessment", foreign_keys=[vendor_assessment_id])


class MarginRuleApplication(Base):
    """Applied margin rule audit for quotation-level business flow."""
    __tablename__ = "margin_rule_applications"

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(Integer, ForeignKey("margin_rules.id"), nullable=False)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False)
    quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=False)
    applied_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    previous_margin_percentage = Column(Numeric(5, 2), nullable=True)
    applied_margin_percentage = Column(Numeric(5, 2), nullable=False)
    projected_revenue = Column(Numeric(14, 2), default=0)
    projected_cogs = Column(Numeric(14, 2), default=0)
    projected_profit = Column(Numeric(14, 2), default=0)
    applied_at = Column(DateTime(timezone=True), server_default=func.now())

    rule = relationship("MarginRule", back_populates="applications")
    project = relationship("Project")
    quotation = relationship("Quotation", back_populates="margin_rule_applications")
    applier = relationship("User", foreign_keys=[applied_by])


class QuotationLineItem(Base):
    """Quotation line item model."""
    __tablename__ = "quotation_line_items"

    id = Column(Integer, primary_key=True, index=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=False)
    pricing_item_id = Column(Integer, ForeignKey("pricing_items.id"), nullable=True)
    name = Column(String(200), nullable=False)
    description = Column(Text)
    quantity = Column(Numeric(10, 2), default=1)
    unit_price = Column(Numeric(12, 2), nullable=False)
    line_total = Column(Numeric(12, 2), default=0)
    category = Column(String(100))
    cost_type = Column(Enum(CostTypeEnum), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    quotation = relationship("Quotation", back_populates="line_items")
    pricing_item = relationship("PricingItem", back_populates="quotation_line_items")

    @property
    def sku(self):
        if self.pricing_item is None:
            return None
        return self.pricing_item.sku


class FinancialMetrics(Base):
    """Financial metrics model."""
    __tablename__ = "financial_metrics"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=True)
    revenue = Column(Numeric(14, 2), default=0)
    cogs = Column(Numeric(14, 2), default=0)
    gross_margin = Column(Numeric(14, 2), default=0)
    gross_margin_percentage = Column(Numeric(5, 2), default=0)
    win_probability = Column(Numeric(3, 2), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project", back_populates="financial_metrics")
    quotation = relationship("Quotation", back_populates="financial_metrics")


class SystemSetting(Base):
    """System settings model for admin-configurable platform parameters."""
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(120), unique=True, index=True, nullable=False)
    value_json = Column(Text, nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    updater = relationship("User", foreign_keys=[updated_by])


# Import bank-side models
from .bank_side import (
    ProjectBaseline,
    CustomizationPricingRule,
    VendorProposalAssessment,
    ProjectBenchmark,
    AIPredictionLog,
    RfpInvitation,
    RfpDocument,
    RfpDraft,
    ConfidenceLevelEnum,
    EstimationMethodEnum,
    ApprovalStageEnum,
    ApprovalStatusEnum,
)
