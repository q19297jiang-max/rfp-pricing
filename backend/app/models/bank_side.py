"""Bank-side feature models.

This module contains new models for bank-side features:
- ProjectBaseline: Internal cost estimates for vendor comparison
- CustomizationPricingRule: Rules for pricing custom requirements
- VendorProposalAssessment: Bank's assessment of supplier quotes
- ProjectBenchmark: Historical anonymized project data
- AIPredictionLog: Track AI predictions for model improvement
"""

from sqlalchemy import Column, Integer, String, DateTime, Text, Numeric, ForeignKey, Enum, Boolean, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..core.database import Base
import enum


class ConfidenceLevelEnum(str, enum.Enum):
    """Confidence level for predictions."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class EstimationMethodEnum(str, enum.Enum):
    """Estimation method."""
    AI_PREDICTED = "ai_predicted"
    MANUAL = "manual"
    HYBRID = "hybrid"


class ApprovalStageEnum(str, enum.Enum):
    """Approval stage for baselines."""
    TECHNICAL = "technical"
    EXECUTIVE = "executive"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class ApprovalStatusEnum(str, enum.Enum):
    """Approval status for current stage."""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"


class ParseStatusEnum(str, enum.Enum):
    """Parse status for documents and AI predictions."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProjectBaseline(Base):
    """Bank's internal cost estimate for a project."""
    __tablename__ = "project_baselines"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    version = Column(Integer, default=1)

    # Baseline identity
    baseline_name = Column(String(200))
    description = Column(Text)

    # Raw estimation data
    estimation_data = Column(JSON)  # Store wizard inputs
    ai_prediction = Column(JSON)  # Store AI prediction results

    # Cost estimates
    estimated_total_cost = Column(Numeric(12, 2))
    estimated_customization_cost = Column(Numeric(12, 2))
    estimated_effort_hours = Column(Integer)
    estimated_duration_weeks = Column(Integer)

    # Metadata
    # Use plain String instead of SQLAlchemy Enum to avoid SQLite value-lookup
    # failures when the DB contains uppercase enum names vs lowercase values.
    confidence_level = Column(String(20))  # 'high', 'medium', 'low'
    estimation_method = Column(String(20))  # 'ai_predicted', 'manual', 'hybrid'
    breakdown = Column(JSON)  # {"hardware": X, "software": Y, ...}

    # Comparison reference
    comparable_project_ids = Column(JSON)  # [1, 5, 12]

    # Two-stage approval workflow
    # Stage 1: Technical Review (by architect)
    # Stage 2: Executive Approval (by bank_executive)
    approval_stage = Column(String(20), default='technical')  # 'technical', 'executive', 'approved', 'rejected', 'changes_requested'
    approval_status = Column(String(20), default='pending')  # 'pending', 'approved', 'rejected', 'changes_requested'

    # Technical approval fields
    technical_approver_id = Column(Integer, ForeignKey("users.id"))
    technical_approval_date = Column(DateTime(timezone=True))
    technical_comments = Column(Text)

    # Executive approval fields
    executive_approver_id = Column(Integer, ForeignKey("users.id"))
    executive_approval_date = Column(DateTime(timezone=True))
    executive_comments = Column(Text)

    # Change request details (when sent back for revision)
    change_request_details = Column(Text)

    # Additional notes
    methodology = Column(String(50))  # free-form methodology description
    notes = Column(Text)

    # Creation tracking
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Legacy fields (deprecated - kept for backward compatibility)
    # Use technical_approver_id and executive_approver_id instead
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    project = relationship("Project", foreign_keys=[project_id], back_populates="baselines")
    creator = relationship("User", foreign_keys=[created_by])
    technical_approver = relationship("User", foreign_keys=[technical_approver_id])
    executive_approver = relationship("User", foreign_keys=[executive_approver_id])
    # Legacy relationship (deprecated)
    approver = relationship("User", foreign_keys=[approved_by])


class CustomizationPricingRule(Base):
    """Rules for pricing customization requirements."""
    __tablename__ = "customization_pricing_rules"

    id = Column(Integer, primary_key=True, index=True)
    rule_name = Column(String(200), unique=True, nullable=False)
    category = Column(String(100))  # e.g., "loyalty_program", "co_brand"

    # Pricing
    base_price = Column(Numeric(12, 2), nullable=False)
    unit = Column(String(50))  # per_card, per_account, fixed, tiered
    complexity_multiplier = Column(Numeric(5, 2))  # 1.0 = standard
    effort_hours_base = Column(Integer)

    # Metadata
    description = Column(Text)
    active_from = Column(DateTime(timezone=True), server_default=func.now())
    active_until = Column(DateTime(timezone=True))
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationship
    creator = relationship("User")


class VendorProposalAssessment(Base):
    """Bank's assessment of supplier quote."""
    __tablename__ = "vendor_proposal_assessments"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    quotation_id = Column(Integer, ForeignKey("quotations.id"), nullable=False)

    # Comparison scores (0-100)
    technical_score = Column(Integer)
    commercial_score = Column(Integer)
    risk_score = Column(Integer)      # explicit risk score field (lower = riskier)
    overall_score = Column(Integer)

    # Ranking
    rank_position = Column(Integer)   # 1 = best, 2 = second-best, etc.

    # Baseline comparison
    total_price_vs_baseline = Column(String(50))  # below, within_range, above
    variance_percentage = Column(Numeric(8, 2))
    variance_amount = Column(Numeric(12, 2))

    # AI / manual analysis results
    risk_level = Column(String(20))   # low, medium, high  (narrative, not numeric)
    risk_factors = Column(JSON)       # list of {type, severity, description}
    price_anomalies = Column(JSON)
    missing_items = Column(JSON)
    strengths = Column(JSON)          # list of strength strings
    weaknesses = Column(JSON)         # list of weakness strings
    risks = Column(JSON)              # list of risk strings (distinct from risk_factors)
    recommendations = Column(Text)   # free-text recommendation summary

    # Decision
    recommendation = Column(String(50))  # recommended, conditional, not_recommended
    notes = Column(Text)
    decision = Column(String(20), default="pending")  # pending, analyzed, approved, rejected, error

    # Metadata
    assessed_by = Column(Integer, ForeignKey("users.id"))
    assessment_date = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project")
    quotation = relationship("Quotation", foreign_keys=[quotation_id])
    assessor = relationship("User")


class ProjectBenchmark(Base):
    """Anonymized historical project data for benchmarking."""
    __tablename__ = "project_benchmarks"

    id = Column(Integer, primary_key=True, index=True)
    source_project_id = Column(Integer, ForeignKey("projects.id"))  # Reference to original

    # Direct baseline reference (used by the /save bookmark feature)
    baseline_id = Column(Integer, ForeignKey("project_baselines.id"), nullable=True, index=True)

    # Human-readable label for saved benchmarks
    name = Column(String(200))
    description_text = Column(Text)  # use description_text to avoid shadowing Column descriptor

    # Categorization
    project_type = Column(String(100))  # e.g., "credit_card_issuance"
    project_category = Column(String(100))  # e.g., "new_launch", "enhancement"
    volume_scale = Column(String(50))  # small, medium, large, enterprise

    # Metrics (anonymized)
    cost_range = Column(String(50))  # "$500K-$1M"
    cost_per_unit = Column(Numeric(10, 2))
    customization_pct = Column(Numeric(5, 2))

    # Time metrics
    duration_weeks = Column(Integer)
    on_time_delivery = Column(Boolean)

    # Outcome
    outcome = Column(String(50))  # successful, challenged, failed
    lessons_learned = Column(Text)

    # Similarity matching tags
    feature_tags = Column(JSON)
    tech_stack_tags = Column(JSON)
    tags = Column(JSON)  # generic tags list used by the /save bookmark endpoint

    # Ownership
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AIPredictionLog(Base):
    """Track AI predictions for model improvement."""
    __tablename__ = "ai_prediction_logs"

    id = Column(Integer, primary_key=True, index=True)
    prediction_type = Column(String(50))  # project_size, cost_estimation, quote_analysis
    input_data = Column(JSON)
    prediction_result = Column(JSON)
    model_version = Column(String(50))
    confidence_score = Column(Numeric(5, 2))

    # Feedback loop
    actual_outcome = Column(JSON)  # Filled after project completion
    accuracy_score = Column(Numeric(5, 2))
    feedback_from = Column(Integer, ForeignKey("users.id"))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    outcome_recorded_at = Column(DateTime(timezone=True))

    # Relationship
    feedback_provider = relationship("User")


class RfpInvitation(Base):
    """RFP invitation to suppliers."""
    __tablename__ = "rfp_invitations"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    invitation_date = Column(DateTime(timezone=True), server_default=func.now())
    # Aliases used by the API layer — map to the same datetime columns
    sent_at = Column(DateTime(timezone=True))          # when the invitation email was dispatched
    viewed_at = Column(DateTime(timezone=True))        # when the supplier first opened the invite
    viewed_date = Column(DateTime(timezone=True))      # legacy alias kept for back-compat
    responded_at = Column(DateTime(timezone=True))     # when the supplier submitted a quote / declined
    status = Column(String(20), default="pending")  # 'pending', 'sent', 'viewed', 'accepted', 'declined'
    message = Column(Text)    # optional personalised message to the supplier
    questions = Column(Text)  # supplier questions sent back
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project")
    supplier = relationship("User")


class RfpDocument(Base):
    """Documents attached to RFPs.

    Supports two usage patterns:
    1. Reference an existing Document row (document_id FK) — used when the
       bank attaches a previously-uploaded file to an RFP.
    2. Direct file storage (file_name / file_path) — used when a file is
       uploaded directly through the RFP publishing wizard.

    Both patterns are valid; only one set of fields will be populated per row.
    """
    __tablename__ = "rfp_documents"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)

    # Pattern 1: reference an existing Document row
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=True)

    # Pattern 2: direct file storage
    document_type = Column(String(50))  # 'requirements', 'specifications', 'custom', 'nda'
    file_name = Column(String(255))
    file_path = Column(String(500))
    file_size = Column(Integer)
    mime_type = Column(String(100))
    uploaded_by = Column(Integer, ForeignKey("users.id"))

    # Metadata used by the publishing wizard
    is_required = Column(Boolean, default=True)
    description = Column(Text)
    order = Column(Integer, default=1)  # display/download order

    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    project = relationship("Project")
    uploader = relationship("User", foreign_keys=[uploaded_by])


class RfpDraft(Base):
    """Draft state of RFP publishing wizard.

    Stores each section of the RFP as an individual column (matching the
    API schema) AND as a raw ``step_data`` JSON blob (for future wizard
    step-resume support).  Both are kept in sync by the API layer.
    """
    __tablename__ = "rfp_drafts"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)

    # Individual section columns (used by the API create/update/get endpoints)
    title = Column(String(500))
    cover_letter = Column(Text)
    requirements_summary = Column(Text)
    scope_of_work = Column(Text)
    technical_requirements = Column(Text)
    compliance_requirements = Column(Text)
    pricing_requirements = Column(Text)
    evaluation_criteria = Column(Text)
    timeline = Column(Text)
    terms_and_conditions = Column(Text)
    status = Column(String(20), default="draft")  # 'draft', 'published'

    # Raw wizard step state (JSON blob used for step-resume)
    step_data = Column(JSON, nullable=True, default=dict)
    current_step = Column(Integer, default=1)

    last_saved = Column(DateTime(timezone=True), server_default=func.now())
    expires_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relationships
    project = relationship("Project")
    user = relationship("User")
