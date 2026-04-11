# Bank-Side Features - Platform Extension Design

**Date:** 2026-04-09
**Project:** RFP Pricing Platform
**Type:** Feature Extension (Add-On)
**Status:** Draft

---

## Overview

This document outlines **new features to add** to the existing RFP Pricing Platform to support **Banks as Buyers**. The platform becomes a **dual-sided marketplace** connecting:

- **Banks (Buyers)**: Plan projects, estimate costs, publish RFPs, evaluate vendors
- **Suppliers (Sellers)**: *Existing Phase 1 features - quotations, margin rules, project workflow*

**Key Principle**: All existing Phase 1 supplier features remain unchanged. This is purely additive.

---

## 1. Feature Summary

### Existing Supplier Features (Phase 1) ✅ Keep As-Is
| Feature | Description | Status |
|---------|-------------|--------|
| User Authentication | JWT auth with role-based permissions | ✅ No change |
| Pricing Catalog | Categories, items, cost types | ✅ No change |
| Margin Rules | Conditions, actions, priority-based | ✅ No change |
| Projects | DRAFT→UNDER_REVIEW→SUBMITTED→WON/LOST | ✅ No change |
| Quotations | Line items, margin calculation | ✅ No change |
| Dashboard | Stats for suppliers | ✅ No change |
| Financial Metrics | Revenue, COGS, margin | ✅ No change |
| Document Upload | File storage per project | ✅ No change |

### New Bank Features (Phase 2+) 🆕 To Add
| Feature | Description | Priority |
|---------|-------------|----------|
| **Project Estimation** | AI-powered cost/effort prediction | P0 |
| **Cost Baselines** | Internal estimates for vendor comparison | P0 |
| **Customization Calculator** | Price custom requirements | P0 |
| **RFP Publisher** | Publish requirements to suppliers | P0 |
| **Vendor Comparison** | Side-by-side quote comparison | P1 |
| **Quote Analysis** | AI anomaly detection, risk assessment | P1 |
| **Historical Benchmarking** | Learn from past projects | P2 |
| **Requirement Extraction** | AI parse docs for requirements | P2 |

---

## 2. User Model Extension

### Current User Roles (Phase 1)
```python
# Existing - NO CHANGE
class User(Base):
    id: int
    username: str
    email: str
    role: Enum("admin", "sales")  # <- Keep these
    is_active: bool
```

### Extended User Roles (Add-On)
```python
# ADD to existing enum
class UserRole(str, Enum):
    ADMIN = "admin"              # Existing - Platform admin
    SALES = "sales"              # Existing - Supplier sales rep
    BANK_USER = "bank_user"      # NEW - Bank procurement/PM
    BANK_EXECUTIVE = "bank_executive"  # NEW - Bank approver

# ADD organization context
class User(Base):
    # ... existing fields ...
    organization_type: Optional[str] = "supplier"  # NEW: "bank" or "supplier"
    organization_id: Optional[int]  # NEW: Link to org (if multi-tenant)
```

### Permission Matrix Update

```
Action                        | Admin | Sales (Supplier) | Bank User | Bank Exec
------------------------------|-------|------------------|-----------|----------
View own projects             |   ✓   |        ✓         |     ✓     |     ✓
Create projects               |   ✓   |        ✓         |     ✓     |     ✓
Manage pricing catalog        |   ✓   |        ✓         |     ✓     |     ✗
Manage margin rules           |   ✓   |        ✓         |     ✗     |     ✗
Create quotations             |   ✓   |        ✓         |     ✗     |     ✗
Create cost baselines         |   ✓   |        ✗         |     ✓     |     ✗
Publish RFPs to suppliers     |   ✓   |        ✗         |     ✓     |     ✗
View all supplier quotes      |   ✓   |        ✗         |     ✓     |     ✓
Compare vendors               |   ✓   |        ✗         |     ✓     |     ✓
Approve project baselines     |   ✓   |        ✗         |     ✗     |     ✓
Access historical benchmarks  |   ✓   |        ✗         |     ✓     |     ✓
```

---

## 3. Data Model Additions

### New Tables (Do Not Affect Existing Tables)

```python
# NEW: Bank's internal cost estimate
class ProjectBaseline(Base):
    """Internal cost estimate for vendor comparison."""
    __tablename__ = "project_baselines"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))  # Link to existing Project
    version = Column(Integer, default=1)

    # Cost estimates
    estimated_total_cost = Column(Numeric(12, 2))
    estimated_customization_cost = Column(Numeric(12, 2))
    estimated_effort_hours = Column(Integer)
    estimated_duration_weeks = Column(Integer)

    # Metadata
    confidence_level = Column(String(20))  # high, medium, low
    estimation_method = Column(String(50))  # ai_predicted, manual, hybrid
    breakdown = Column(JSON)  # {"hardware": X, "software": Y, ...}

    # Comparison reference
    comparable_project_ids = Column(JSON)  # [1, 5, 12]

    # Approval workflow
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)
    approved_by = Column(Integer, ForeignKey("users.id"))
    approved_at = Column(DateTime)

    project = relationship("Project", back_populates="baselines")

# NEW: Pricing rules for customizations
class CustomizationPricingRule(Base):
    """Rules for pricing customization requirements."""
    __tablename__ = "customization_pricing_rules"

    id = Column(Integer, primary_key=True)
    rule_name = Column(String(200), unique=True)
    category = Column(String(100))  # e.g., "loyalty_program", "co_brand"

    # Pricing
    base_price = Column(Numeric(12, 2))
    unit = Column(String(50))  # per_card, per_account, fixed, tiered
    complexity_multiplier = Column(Numeric(5, 2))  # 1.0 = standard
    effort_hours_base = Column(Integer)

    # Metadata
    description = Column(Text)
    active_from = Column(Date)
    active_until = Column(Date)
    created_by = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: Bank's assessment of vendor proposal
class VendorProposalAssessment(Base):
    """Assessment of supplier quote vs baseline."""
    __tablename__ = "vendor_proposal_assessments"

    id = Column(Integer, primary_key=True)
    project_id = Column(Integer, ForeignKey("projects.id"))
    quotation_id = Column(Integer, ForeignKey("quotations.id"))

    # Comparison scores
    technical_score = Column(Integer)  # 0-100
    commercial_score = Column(Integer)  # 0-100
    overall_score = Column(Integer)  # 0-100

    # Baseline comparison
    total_price_vs_baseline = Column(String(50))  # below, within, above
    variance_percentage = Column(Numeric(8, 2))
    variance_amount = Column(Numeric(12, 2))

    # AI analysis results
    risk_level = Column(String(20))  # low, medium, high
    risk_factors = Column(JSON)  # Identified risks
    price_anomalies = Column(JSON)  # AI-detected anomalies
    missing_items = Column(JSON)  # Required items not quoted

    # Decision
    recommendation = Column(String(50))  # recommended, conditional, not_recommended
    notes = Column(Text)
    decision = Column(String(20))  # pending, approved, rejected

    assessed_by = Column(Integer, ForeignKey("users.id"))
    assessment_date = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project")
    quotation = relationship("Quotation")

# NEW: Historical benchmark data (anonymized)
class ProjectBenchmark(Base):
    """Anonymized historical project data for benchmarking."""
    __tablename__ = "project_benchmarks"

    id = Column(Integer, primary_key=True)
    source_project_id = Column(Integer, ForeignKey("projects.id"))  # Reference to original

    # Categorization
    project_type = Column(String(100))  # e.g., "credit_card_issuance"
    project_category = Column(String(100))  # e.g., "new_launch", "enhancement"
    volume_scale = Column(String(50))  # small, medium, large, enterprise

    # Metrics (anonymized)
    cost_range = Column(String(50))  # "$500K-$1M"
    cost_per_unit = Column(Numeric(10, 2))
    customization_pct = Column(Numeric(5, 2))

    # Outcome
    duration_weeks = Column(Integer)
    outcome = Column(String(50))  # successful, challenged, failed
    lessons_learned = Column(Text)

    # Similarity matching tags
    feature_tags = Column(JSON)  # ["loyalty", "contactless", ...]
    tech_stack_tags = Column(JSON)

    created_at = Column(DateTime, default=datetime.utcnow)

# NEW: AI prediction tracking
class AIPredictionLog(Base):
    """Track AI predictions for model improvement."""
    __tablename__ = "ai_prediction_logs"

    id = Column(Integer, primary_key=True)
    prediction_type = Column(String(50))  # project_size, cost_estimation, quote_analysis
    input_data = Column(JSON)
    prediction_result = Column(JSON)
    model_version = Column(String(50))
    confidence_score = Column(Numeric(5, 2))

    # Feedback loop
    actual_outcome = Column(JSON)  # Filled after project completion
    accuracy_score = Column(Numeric(5, 2))
    feedback_from = Column(Integer, ForeignKey("users.id"))

    created_at = Column(DateTime, default=datetime.utcnow)
    outcome_recorded_at = Column(DateTime)
```

### Existing Table Extensions (Add Columns, Keep Backward Compatible)

```python
# EXTEND existing Project table
class Project(Base):
    # ... ALL EXISTING FIELDS UNCHANGED ...

    # NEW bank-side fields (all optional with defaults)
    organization_type = Column(String(20), default="supplier")  # "bank" or "supplier"
    published_to_suppliers = Column(Boolean, default=False)
    rfp_deadline = Column(DateTime)

    # NEW links to new features
    current_baseline_id = Column(Integer, ForeignKey("project_baselines.id"))
    required_customizations = Column(JSON)  # [{"type": "loyalty", "complexity": "high"}]

    # NEW bank planning fields
    target_budget = Column(Numeric(12, 2))  # May be hidden from suppliers
    risk_tolerance = Column(String(20))  # low, medium, high

    # NEW relationships
    baselines = relationship("ProjectBaseline", back_populates="project")
    assessments = relationship("VendorProposalAssessment", back_populates="project")

# EXTEND existing Quotation table
class Quotation(Base):
    # ... ALL EXISTING FIELDS UNCHANGED ...

    # NEW assessment fields (all optional)
    assessment_status = Column(String(20), default="pending")
    vendor_assessment_id = Column(Integer, ForeignKey("vendor_proposal_assessments.id"))
    ai_analysis = Column(JSON)  # AI-detected insights
    rank_position = Column(Integer)  # Position in comparison

    # NEW relationships
    assessments = relationship("VendorProposalAssessment", back_populates="quotation")
```

---

## 4. New API Endpoints

All new endpoints are **additions**. No existing endpoints are modified.

### Bank-Side Project APIs

```python
# Project Estimation & Baselines
POST   /api/v1/projects/{id}/estimate
    # Generate AI-powered cost/effort estimate
    # Returns: Prediction with confidence, comparable projects

GET    /api/v1/projects/{id}/baseline
    # Get current baseline for project

POST   /api/v1/projects/{id}/baseline
    # Create manual baseline (user input)

PUT    /api/v1/projects/{id}/baseline
    # Update baseline (adjust manually)

POST   /api/v1/projects/{id}/baseline/approve
    # Approve baseline (executive approval required)
    # Locks baseline for vendor comparison

# RFP Management
POST   /api/v1/projects/{id}/publish
    # Publish RFP to selected suppliers
    # Sends notifications, sets deadline

GET    /api/v1/projects/{id}/suppliers
    # List invited/submitted suppliers

GET    /api/v1/projects/{id}/quotes
    # Get all submitted quotes for comparison

# Vendor Assessment
POST   /api/v1/quotations/{id}/assess
    # Start AI + human assessment of quote

PUT    /api/v1/quotations/{id}/assess
    # Update assessment scores and notes

GET    /api/v1/quotations/{id}/analysis
    # Get AI analysis results (anomalies, risks)

GET    /api/v1/projects/{id}/comparison
    # Side-by-side vendor comparison view
    # Returns: ranked list with scores, comparisons

POST   /api/v1/projects/{id}/select-vendor
    # Select winning vendor
    # Notifies all suppliers, archives project

# Customization Pricing
GET    /api/v1/customization-rules
    # List all customization pricing rules

POST   /api/v1/customization-rules
    # Create new rule (admin only)

GET    /api/v1/customization-rules/{id}/calculate
    # Calculate cost for customization
    # Input: customization_type, complexity, volume
    # Returns: estimated cost and effort hours

# Benchmarking
GET    /api/v1/benchmarks
    # Search historical projects
    # Query params: project_type, volume_scale, outcome
    # Returns: anonymized list with ranges

GET    /api/v1/benchmarks/{id}
    # Get benchmark details

POST   /api/v1/projects/{id}/find-similar
    # Find comparable historical projects
    # Uses: project type, volume, features

# AI Services
POST   /api/v1/ai/predict-size
    # Predict project size from requirements
    # Input: project_type, volume_metrics, features
    # Returns: cost estimate, effort, duration

POST   /api/v1/ai/extract-requirements
    # Extract requirements from uploaded document
    # Input: file_id
    # Returns: structured requirements, features, volume

POST   /api/v1/ai/analyze-quote
    # Analyze vendor quote for anomalies
    # Input: quotation_id, baseline_id
    # Returns: anomalies, missing items, risk score
```

---

## 5. New Frontend Pages

### Bank User Pages

```
/project/:id/estimate              → Project Estimation
    - AI-generated estimate display
    - Comparable projects reference
    - Manual adjustment controls
    - Baseline approval workflow

/project/:id/customizations        → Customization Builder
    - Catalog of customization options
    - Real-time cost calculator
    - Complexity multipliers

/project/:id/publish               → RFP Publisher
    - Select suppliers to invite
    - Configure RFP visibility
    - Set deadline
    - Preview before publishing

/project/:id/comparison            → Vendor Comparison
    - Side-by-side quote comparison
    - AI analysis insights
    - Scoring matrix
    - Risk assessment
    - Select winner action

/benchmarks                        → Historical Benchmarking
    - Search historical projects
    - Filter by type, size, outcome
    - Anonymized cost ranges
    - Lessons learned
```

### Modified Existing Pages (Add Features, Don't Remove)

```
/project/:id                       → Project Detail
    + Add: Baseline status indicator
    + Add: RFP publishing status
    + Add: Vendor comparison summary
    (All existing supplier features kept)

/dashboard                         → Dashboard
    + Add: Bank-specific metrics toggle
    + Add: Open RFPs count (bank view)
    (All existing supplier metrics kept)

/projects                          → Projects List
    + Add: Filter by organization type
    + Add: RFP status indicators
    (All existing features kept)
```

---

## 6. Bank-Side Workflows

### Workflow 1: Project Planning & RFP Publication

```
┌─────────────────────────────────────────────────────────────────┐
│                  BANK: PROJECT PLANNING                         │
└─────────────────────────────────────────────────────────────────┘

1. CREATE PROJECT
   Bank User → Create new project
   - Select project type (credit card, wallet, etc.)
   - Enter basic info (name, internal customer)
   - Set timeline and target budget (optional)

2. DEFINE REQUIREMENTS
   Bank User → Specify what they need
   - Select features from catalog (existing feature)
   - Add custom requirements
   - Specify volume (cards, accounts, countries)
   - Upload supporting documents

3. AI ESTIMATION (NEW)
   System → Generate cost estimate
   - Analyze requirements + historical data
   - Predict cost, effort, duration
   - Find comparable projects
   - Show confidence level

4. ADJUST BASELINE (NEW)
   Bank User → Fine-tune estimate
   - Review AI prediction
   - Adjust manually if needed
   - Add customization items
   - Calculate customization costs

5. APPROVE BASELINE (NEW)
   Bank Executive → Approve for RFP
   - Review estimate
   - Approve or request changes
   - Baseline locked for comparison

6. PUBLISH RFP (NEW)
   Bank User → Send to suppliers
   - Select suppliers to invite
   - Set submission deadline
   - Choose visibility (show budget or not)
   - Publish and notify
```

### Workflow 2: Vendor Evaluation & Selection

```
┌─────────────────────────────────────────────────────────────────┐
│                  BANK: VENDOR EVALUATION                        │
└─────────────────────────────────────────────────────────────────┘

1. COLLECT QUOTES
   System → Track submissions
   - Monitor deadline
   - Receive supplier quotations
   - Notify bank of new submissions

2. AI ANALYSIS (NEW)
   System → Analyze each quote
   - Compare vs baseline
   - Detect price anomalies
   - Identify missing items
   - Calculate risk score

3. HUMAN ASSESSMENT (NEW)
   Bank User → Evaluate vendors
   - Review AI analysis
   - Conduct technical review
   - Adjust scores
   - Add qualitative notes

4. COMPARISON VIEW (NEW)
   Bank User → Side-by-side comparison
   - See all vendors ranked
   - Compare prices, scores, risks
   - View strengths/weaknesses

5. DECISION (NEW)
   Bank User/Executive → Select winner
   - Choose winning vendor
   - Document rationale
   - Notify all suppliers
   - Archive for benchmarking
```

### Workflow 3: Supplier Response (Existing Phase 1)

```
┌─────────────────────────────────────────────────────────────────┐
│               SUPPLIER: RESPOND TO RFP (Existing)               │
└─────────────────────────────────────────────────────────────────┘

1. RECEIVE RFP NOTIFICATION
   Supplier → Gets notified of new RFP
   - View requirements
   - Download documents

2. CREATE QUOTATION (Existing Feature)
   Supplier → Prepare quote
   - Add line items from catalog
   - Set quantities and prices
   - Apply margin rules
   - Calculate totals

3. SUBMIT QUOTATION (Existing Feature)
   Supplier → Send to bank
   - Review final quote
   - Submit before deadline
```

---

## 7. AI/ML Features (Add-On)

### Feature 1: Project Size Prediction (NEW)

**Purpose**: Help banks estimate project cost and effort from requirements

**Input**:
- Project type (credit card, digital wallet, etc.)
- Volume metrics (cards, accounts, countries)
- Feature requirements
- Customization needs

**Output**:
```json
{
  "estimated_cost": 1250000,
  "confidence_level": "high",
  "effort_hours": 3200,
  "duration_weeks": 26,
  "breakdown": {
    "hardware": 400000,
    "software": 600000,
    "customization": 250000
  },
  "comparable_projects": [12, 45, 78],
  "confidence_interval": [1100000, 1400000]
}
```

**Implementation**: Local Qwen3.5-9B via Ollama for pattern recognition + rule-based engine
- **Phase 1**: Rule-based with historical averages + LLM-enhanced context analysis
- **Phase 2**: Regression model + LLM fine-tuning
- **Phase 3**: Ensemble model with feedback learning

### Feature 2: Requirement Extraction (NEW)

**Purpose**: Parse uploaded documents to extract structured requirements

**Input**: PDF/Word/Excel document

**Output**:
```json
{
  "features": ["loyalty_program", "contactless", "mobile_app"],
  "volume_metrics": {
    "cards": 1000000,
    "countries": 5,
    "languages": 3
  },
  "customizations": [
    {"type": "loyalty", "complexity": "high"},
    {"type": "co_brand", "complexity": "medium"}
  ],
  "confidence_score": 0.87
}
```

**Implementation**: Local Qwen3.5-9B via Ollama for intelligent extraction + LangChain document loaders

### Feature 3: Quote Analysis (NEW)

**Purpose**: Detect anomalies and assess vendor proposals

**Input**: Vendor quotation + Bank baseline

**Output**:
```json
{
  "total_price_vs_baseline": "above",
  "variance_percentage": 15.5,
  "anomalies": [
    {
      "item": "card_personalization",
      "issue": "significantly_above_market",
      "baseline": 2.50,
      "quoted": 4.00,
      "variance": "+60%"
    }
  ],
  "missing_items": ["emv_certification", "pci_compliance"],
  "risk_level": "medium",
  "recommendation": "conditional"
}
```

**Implementation**: Rule-based anomaly detection + Local Qwen3.5-9B for contextual analysis

---

## 7.1 Local AI Infrastructure (Qwen3.5-9B via Ollama)

### Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                       AI LAYER (Local)                           │
├──────────────────────────────────────────────────────────────────┤
│                                                                  │
│  ┌────────────────────────────────────────────────────────┐     │
│  │              Ollama (Local LLM Server)                  │     │
│  │              Model: qwen3.5:9b                          │     │
│  │              Endpoint: http://127.0.0.1:11434           │     │
│  └────────────────────┬───────────────────────────────────┘     │
│                       │                                          │
│                       ▼                                          │
│  ┌────────────────────────────────────────────────────────┐     │
│  │         AI Service Orchestrator (Python)               │     │
│  │  - ollama.py client wrapper                           │     │
│  │  - Prompt engineering templates                       │     │
│  │  - Response parsing & validation                      │     │
│  └────────────────────┬───────────────────────────────────┘     │
│                       │                                          │
│         ┌─────────────┴─────────────┐                           │
│         ▼                           ▼                           │
│  ┌──────────────┐          ┌──────────────┐                    │
│  │  Predict     │          │  Extract     │                    │
│  │  Service     │          │  Service     │                    │
│  └──────────────┘          └──────────────┘                    │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

### Environment Configuration

Already configured in `backend/config/chat_runtime_config.json`:
```json
{
    "CHAT_AGENT_LLM_PROVIDER": "ollama",
    "OLLAMA_BASE_URL": "http://127.0.0.1:11434",
    "OLLAMA_MODEL": "qwen3.5:9b"
}
```

### Dependencies

```bash
# Add to requirements.txt
ollama>=0.1.0           # Ollama Python client
langchain>=0.1.0        # Document loading
langchain-community>=0.0.20  # Community loaders
pypdf>=3.0.0            # PDF parsing
python-docx>=0.8.11     # Word parsing
openpyxl>=3.0.0         # Excel parsing
```

---

## 8. Implementation Plan

### Phase 1A: Data Model & Basic APIs (2-3 weeks)
- [ ] Add new database tables (baseline, assessments, benchmarks, etc.)
- [ ] Extend existing Project/Quotation tables (add columns)
- [ ] Update user role enum
- [ ] Create CRUD APIs for new entities
- [ ] Update authentication to handle bank users

### Phase 1B: Bank Estimation UI (3-4 weeks)
- [ ] Frontend: Project Estimation page
- [ ] Frontend: Customization Builder page
- [ ] Frontend: Baseline approval workflow
- [ ] Frontend: RFP Publisher page
- [ ] API integration for all above

### Phase 2A: AI Integration (4-5 weeks)
- [ ] Set up Claude API integration
- [ ] Implement project size prediction (rule-based v1)
- [ ] Implement requirement extraction from documents
- [ ] Implement quote anomaly detection
- [ ] AI service orchestrator

### Phase 2B: Vendor Evaluation (3-4 weeks)
- [ ] Frontend: Vendor Comparison page
- [ ] Frontend: Assessment scoring UI
- [ ] API: Assessment endpoints
- [ ] Workflow: Vendor selection

### Phase 3: Benchmarking (3-4 weeks)
- [ ] Data anonymization utilities
- [ ] Benchmark search APIs
- [ ] Frontend: Benchmark explorer
- [ ] Similar project matching

---

## 9. Migration Strategy

### Database Migration
```sql
-- Add new columns to existing tables (backward compatible)
ALTER TABLE projects ADD COLUMN organization_type VARCHAR(20) DEFAULT 'supplier';
ALTER TABLE projects ADD COLUMN published_to_suppliers BOOLEAN DEFAULT FALSE;
ALTER TABLE projects ADD COLUMN rfp_deadline TIMESTAMP;
ALTER TABLE projects ADD COLUMN current_baseline_id INTEGER;
ALTER TABLE projects ADD COLUMN required_customizations JSON;
ALTER TABLE projects ADD COLUMN target_budget NUMERIC(12, 2);
ALTER TABLE projects ADD COLUMN risk_tolerance VARCHAR(20);

ALTER TABLE quotations ADD COLUMN assessment_status VARCHAR(20) DEFAULT 'pending';
ALTER TABLE quotations ADD COLUMN vendor_assessment_id INTEGER;
ALTER TABLE quotations ADD COLUMN ai_analysis JSON;
ALTER TABLE quotations ADD COLUMN rank_position INTEGER;

-- Create new tables
CREATE TABLE project_baselines (...);
CREATE TABLE customization_pricing_rules (...);
CREATE TABLE vendor_proposal_assessments (...);
CREATE TABLE project_benchmarks (...);
CREATE TABLE ai_prediction_logs (...);

-- Update user role enum (data migration)
ALTER TABLE users MODIFY COLUMN role ENUM('admin', 'sales', 'bank_user', 'bank_executive');

-- Existing sales users remain as sales (supplier role)
-- No data loss, all additive changes
```

### Code Compatibility
- All existing Phase 1 APIs remain functional
- Existing supplier workflows unchanged
- New features behind feature flags/permissions
- Progressive frontend updates

---

## 10. Testing Strategy

### Unit Tests
- [ ] New model tests (baseline, assessment, benchmark)
- [ ] New API endpoint tests
- [ ] Bank user permission tests
- [ ] AI service tests (mocked)

### Integration Tests
- [ ] Full bank workflow: create → estimate → publish → compare
- [ ] Supplier + bank interaction
- [ ] Multi-user scenarios (bank user + supplier)

### E2E Tests
- [ ] Bank creates project and publishes RFP
- [ ] Supplier receives and submits quote
- [ ] Bank evaluates and selects vendor

---

## 11. Open Questions

1. **Multi-tenancy**: Should this support multiple banks, or single-bank deployment?
2. **Supplier Pool**: How are suppliers verified/onboarded?
3. **Budget Visibility**: Should banks be able to hide target budget?
4. **AI Training Data**: Where does historical benchmark data come from initially?
5. **Pricing**: Who pays for the platform - banks, suppliers, or both?

---

## 12. Next Steps

1. **Validate requirements** with bank stakeholders
2. **Prioritize features** based on immediate needs
3. **Set up AI infrastructure** (Claude API access)
4. **Begin Phase 1A** - data model and basic APIs
5. **Create detailed specs** for each new module
