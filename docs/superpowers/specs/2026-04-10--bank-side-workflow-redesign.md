# Bank-Side Workflow Redesign - Design Specification

**Date:** 2026-04-10
**Project:** RFP Pricing Platform - Bank-Side Features Enhancement
**Status:** Design Complete - Pending Implementation

---

## Context

The current bank-side features (AI Project Estimation, Customization Builder, RFP Publisher, Vendor Comparison, Benchmark Explorer) are implemented as single pages without proper workflow structure. Users have expressed that these features feel "too simple" and lack the step-by-step guidance and realistic scenarios needed for effective use.

This design defines an integrated, multi-step workflow experience that guides bank users through the complete RFP lifecycle: from project estimation through vendor selection.

---

## Overview: The Complete User Journey

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        BANK USER WORKFLOW                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  1. CREATE PROJECT                                                          │
│     ├─ Blank form → Enter basic info                                       │
│     └─ Save → Go to Project Detail                                         │
│                                                                              │
│  2. AI ESTIMATION WIZARD (6-step linear)                                    │
│     ├─ Step 1: Project Scope                                               │
│     ├─ Step 2: Volume Metrics                                              │
│     ├─ Step 3: Required Features                                           │
│     ├─ Step 4: Customizations                                              │
│     ├─ Step 5: AI Estimate & Review                                        │
│     ├─ Step 6: Save Baseline                                               │
│     └─ → Return to Project Detail                                          │
│                                                                              │
│  3. BASELINE APPROVAL (on Project Detail)                                  │
│     ├─ Stage 1: Technical Review (architect/engineer)                      │
│     ├─ Stage 2: Executive Approval (bank_executive)                        │
│     └─ → "Publish RFP" button becomes active                               │
│                                                                              │
│  4. RFP PUBLISHING WIZARD (4-step)                                          │
│     ├─ Step 1: Review Requirements & Budget                                │
│     ├─ Step 2: Select Suppliers to Invite                                  │
│     ├─ Step 3: Configure RFP (deadline, visibility, docs)                  │
│     ├─ Step 4: Preview & Publish                                           │
│     └─ → Return to Project Detail (status: "RFP Published")                 │
│                                                                              │
│  5. WAIT FOR QUOTES (Project Detail tracks responses)                       │
│     └─ "Compare Vendors" button appears when quotes received                │
│                                                                              │
│  6. VENDOR COMPARISON (dedicated page)                                      │
│     ├─ View all quotations side-by-side                                    │
│     ├─ AI analysis for each quote                                          │
│     ├─ Score and rank vendors                                              │
│     ├─ Select winner                                                       │
│     └─ → Return to Project Detail (status: "Vendor Selected")               │
│                                                                              │
│  7. CONTRACT PREPARATION (Project Detail)                                   │
│     └─ Checklist: Contract terms, legal review, signature                  │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Section 1: AI Estimation Wizard

### Navigation Pattern
- Top: Progress indicator (Step 1 of 6) with visual dots
- Bottom: "Back" button (disabled on step 1) | "Next" button | "Cancel" button
- Final step: "Save Baseline" button (primary) | "Back" button

### Step 1: Project Scope
**Purpose:** Gather high-level project information
**Fields:**
- Project Type: Credit Card Issuance, Digital Wallet, Payment Gateway, Mobile Banking, Core Banking, Card Processing
- Primary Objective: New market entry, Replace legacy, Add features, Compliance
- Target Timeline: Date picker

**Validation:** Project type and objective required before Next
**Smart Features:** Real-time project type hints

### Step 2: Volume Metrics
**Purpose:** Collect scale metrics that drive cost estimation
**Fields:**
- Cards/Accounts (number)
- Countries (number)
- Transactions/Day (number)

**Smart Features:**
- Real-time range indicators based on project type
- Warning messages for unusually high/low values
- Number formatting with commas

### Step 3: Required Features
**Purpose:** Select standard features from catalog
**UI Pattern:** Grouped checkboxes with search
**Categories:** Core Features, Security & Fraud, Digital Channels
**Smart Features:**
- Real-time count of selected features
- "Add Custom Feature" expands to text input

### Step 4: Customizations
**Purpose:** Add custom requirements with complexity-based pricing
**UI Pattern:** Predefined catalog + user's selected list with complexity sliders
**Smart Features:**
- Predefined customizations with base cost and complexity impact
- Complexity slider (low/medium/high) affects price
- Running total of customization impact

### Step 5: AI Estimate & Review
**Purpose:** Display AI-generated estimate with ability to adjust
**Content:**
- Confidence level indicator (high/medium/low with color coding)
- Total estimated cost (large, prominent)
- Duration and effort hours
- Cost breakdown chart (hardware, software, customization, implementation, other)
- Risk factors list
- Assumptions list
- Manual adjustment field

**Smart Features:**
- Visual breakdown bar chart
- Manual adjustment updates total in real-time
- Expandable "View Detailed Calculation"

### Step 6: Save Baseline
**Purpose:** Final review and save
**Content:**
- Baseline summary
- Notes field (optional)
- Notification checkbox
- "Save Baseline" button

**Post-Save Behavior:**
- Success message
- Auto-navigate to Project Detail page
- Show approval section with "Pending Technical Review"

---

## Section 2: Project Detail Page - Workflow Hub

### Page Structure

**Header:**
- Back button, project name, edit/more options
- Customer, region, status badges

**Workflow Progress:**
- Visual progress bar showing: Created → Estimation → Approval → RFP Published → Vendor Selected
- Current stage highlighted, completed stages checked

**Project Metrics Card:**
- Type, volume, countries, transactions
- Target budget, risk tolerance

**Next Actions Card:**
- Dynamic content based on current workflow stage
- Clear call-to-action buttons with descriptions

**Baselines Section:**
- List of all baselines with approval status
- For pending baselines: show approvers and approval buttons
- For approvers: approve/reject/request changes interface

**RFP Status Section:**
- Current RFP status
- Response tracking
- Action buttons (Publish, Extend Deadline, Add Suppliers)

**Quotations & Vendors Section:**
- Summary of received quotations
- Link to comparison page when quotes available

**Activity Feed:**
- Chronological list of project actions

### Approval System

**Who Can Approve:**
- Stage 1 (Technical Review): architect, admin
- Stage 2 (Executive Approval): bank_executive, admin

**Approval Actions:**
- Approve: Moves to next stage or completes
- Request Changes: Sends back to creator with required changes
- Reject: Marks baseline as rejected

**Approval Interface:**
- Estimate summary display
- Technical review comments
- Approval decision radio buttons
- Reason text field (required for non-approve actions)

**Notifications:**
- Email to approvers when baseline submitted
- Dashboard notification for pending approvals
- Reminder after 24 hours if no action
- Notification to creator on approval completion

---

## Section 3: RFP Publishing Wizard

### Navigation Pattern
- Top: Progress indicator (Step 1 of 4)
- Bottom: "Back" | "Save as Draft" | "Next/Publish"

### Step 1: Review Requirements & Budget
**Purpose:** Confirm project details before inviting vendors
**Content:**
- Project summary (type, objective, timeline, region)
- Volume requirements
- Required features list
- Customizations list
- Budget baseline display

**Budget Visibility Options:**
- Show exact budget
- Show budget range only (±10%)
- Hide budget (recommended)

**Smart Features:**
- "Edit Requirements" button: Exits RFP wizard, returns user to Project Detail with option to restart estimation wizard (previous baseline is preserved, new version is created)
- Budget visibility tips

### Step 2: Select Suppliers
**Purpose:** Choose vendors to invite
**UI Pattern:** Supplier cards with search and filters
**Supplier Card Content:**
- Company name, categories, region
- Star rating and review count
- Specializations
- Recent projects
- Sample reviews
- Invite/checkbox

**Smart Features:**
- Filters by region, category, rating
- Recommendations based on project type
- Minimum/maximum supplier validation
- Search functionality

### Step 3: Configure RFP Settings
**Purpose:** Set deadlines and attach documents
**Fields:**
- Submission deadline (date picker)
- Questions deadline (date picker)
- Expected decision date (date picker)
- Budget visibility selection
- Document uploads
- Notification preferences

**Smart Features:**
- Smart deadline defaults based on project complexity
- Auto-generated documents from project data
- CC recipient field

### Step 4: Preview & Publish
**Purpose:** Final review before publishing
**Content:**
- RFP summary (all settings)
- Invited suppliers list
- Attached documents list
- Vendor preview link
- Confirmation checkboxes
- Email preview

**Post-Publish Behavior:**
- Success message
- Email notifications to suppliers
- Navigate to Project Detail
- Status change to "RFP Published - Waiting for Quotes"

---

## Section 4: Vendor Comparison Page

### Entry Point
- "Compare Vendors" button on Project Detail
- Only active when ≥2 quotations received

### Page Layout

**Header:**
- Back button, project name
- Response count, analysis status, baseline reference

**Quick Actions:**
- Run AI Analysis on All
- Export Comparison

**Vendor Rankings Table:**
- Rank, Vendor Name, Overall Score, Technical Score, Commercial Score, Price indicator
- Visual indicators: ✓ (within 10%), ⚠️ (10-25%), ✗ (>25%)
- Recommendation badges

**Price Comparison Chart:**
- Bar chart comparing all vendors
- Baseline reference line

**Vendor Detail Comparison:**
- Side-by-side vendor selector
- Selected vendor details card
- AI Analysis panel

**AI Analysis Panel:**
- Overall recommendation
- Score breakdown with visual indicators
- Strengths list
- Considerations list
- Risk assessment (schedule, technical, commercial)
- Price anomaly detection
- Negotiation opportunities
- Missing items alert
- Comparable projects reference

**Feature Comparison Matrix:**
- Rows: Features from requirements
- Columns: Vendors
- Cells: ✓ Full, ✓ Partial, ✗ None

**Detailed Breakdown Table:**
- Categories: License/Software, Implementation, Customization, Annual Support
- Per-vendor pricing
- vs Baseline percentage

**Vendor Selection:**
- Radio buttons for each vendor
- Justification field (required for non-recommended)
- Notification checkboxes
- Confirm button

### AI Analysis Features
**Auto-run:** Analysis runs automatically when page loads
**Scoring Components:**
- Technical Score (0-100): Based on feature coverage, capability, experience
- Commercial Score (0-100): Based on price competitiveness, payment terms, support
- Overall Score: Weighted average of technical and commercial

**Analysis Output:**
- Recommendation: Recommended, Conditional, Not Recommended
- Risk level: Low, Medium, High
- Price variance percentage vs baseline
- Negotiation tips
- Missing items detection
- Comparable projects reference

### Post-Selection Behavior
- Success message
- Selected vendor: Congratulations email with next steps
- Non-selected vendors: Thank-you email
- Project stakeholders: Selection notification
- Status change to "Vendor Selected"
- Navigate to Project Detail with contract checklist

---

## Section 5: Contract Preparation

### Location
Project Detail page, appears after vendor selection

### Checklist Items
- Contract terms preparation
- Legal review
- Signature collection
- Implementation planning
- Kickoff meeting scheduling

---

## Technical Implementation Notes

### Frontend Components

**New Components to Create:**
1. `WorkflowProgressIndicator` - Visual progress bar
2. `EstimationWizard` - Container for 6-step estimation
3. `EstimationStep1_ProjectScope` - Project scope form
4. `EstimationStep2_VolumeMetrics` - Volume metrics input
5. `EstimationStep3_RequiredFeatures` - Feature selector
6. `EstimationStep4_Customizations` - Customization builder
7. `EstimationStep5_ReviewEstimate` - Estimate review
8. `EstimationStep6_SaveBaseline` - Save baseline
9. `BaselineApprovalCard` - Approval interface
10. `RfpPublishingWizard` - Container for 4-step RFP publish
11. `RfpStep1_ReviewRequirements` - Requirements review
12. `RfpStep2_SelectSuppliers` - Supplier selector
13. `RfpStep3_ConfigureRfp` - RFP settings
14. `RfpStep4_PreviewPublish` - Preview and publish
15. `VendorComparisonPage` - Enhanced comparison page
16. `VendorRankingsTable` - Rankings display
17. `AIAnalysisPanel` - Analysis details
18. `FeatureComparisonMatrix` - Feature matrix
19. `VendorSelectionForm` - Selection form

**Existing Components to Modify:**
1. `ProjectDetailPage` - Add workflow sections, progress indicator, approval cards
2. `ProjectEstimationPage` - Replace with wizard approach
3. `VendorComparisonPage` - Enhance with new layout

### Backend API Changes

**New Endpoints:**
```
POST   /api/v1/projects/{id}/baselines/{baseline_id}/approve
POST   /api/v1/projects/{id}/baselines/{baseline_id}/reject
POST   /api/v1/projects/{id}/baselines/{baseline_id}/request-changes

GET    /api/v1/projects/{id}/rfp/draft
POST   /api/v1/projects/{id}/rfp/publish
PUT    /api/v1/projects/{id}/rfp/extend-deadline
POST   /api/v1/projects/{id}/rfp/add-suppliers

POST   /api/v1/quotations/analyze-batch
GET    /api/v1/projects/{id}/quotations/comparison-data
POST   /api/v1/projects/{id}/quotations/select-vendor
```

**Schema Changes:**
- `ProjectBaseline`: Add approval fields (stage, status, approver_id, comments, approved_at)
- `Project`: Add rfp_status, rfp_deadline, rfp_settings
- `Quotation`: Add ai_analysis_details field

### Database Schema Additions

```sql
-- Baseline approval tracking
ALTER TABLE project_baselines ADD COLUMN approval_stage VARCHAR(20); -- 'technical', 'executive', 'approved'
ALTER TABLE project_baselines ADD COLUMN approval_status VARCHAR(20); -- 'pending', 'approved', 'rejected', 'changes_requested'
ALTER TABLE project_baselines ADD COLUMN technical_approver_id INTEGER;
ALTER TABLE project_baselines ADD COLUMN technical_approval_date TIMESTAMP;
ALTER TABLE project_baselines ADD COLUMN technical_comments TEXT;
ALTER TABLE project_baselines ADD COLUMN executive_approver_id INTEGER;
ALTER TABLE project_baselines ADD COLUMN executive_approval_date TIMESTAMP;
ALTER TABLE project_baselines ADD COLUMN executive_comments TEXT;
ALTER TABLE project_baselines ADD COLUMN change_request_details TEXT;

-- RFP tracking
ALTER TABLE projects ADD COLUMN rfp_deadline DATE;
ALTER TABLE projects ADD COLUMN rfp_questions_deadline DATE;
ALTER TABLE projects ADD COLUMN rfp_decision_date DATE;
ALTER TABLE projects ADD COLUMN rfp_budget_visibility VARCHAR(20); -- 'exact', 'range', 'hidden'
ALTER TABLE projects ADD COLUMN rfp_status VARCHAR(30); -- 'draft', 'published', 'closed'
ALTER TABLE projects ADD COLUMN selected_vendor_id INTEGER;
ALTER TABLE projects ADD COLUMN vendor_selection_date TIMESTAMP;
ALTER TABLE projects ADD COLUMN vendor_selection_justification TEXT;

CREATE TABLE rfp_invitations (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id),
    supplier_id INTEGER REFERENCES users(id),
    invitation_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    viewed_date TIMESTAMP,
    status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'viewed', 'accepted', 'declined'
    questions TEXT,
    UNIQUE(project_id, supplier_id)
);

CREATE TABLE rfp_documents (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id),
    document_type VARCHAR(50), -- 'requirements', 'specifications', 'custom', 'nda'
    file_name VARCHAR(255),
    file_path VARCHAR(500),
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### State Management

**Wizard State:**
- Each wizard maintains internal state for steps
- Draft saving capability for RFP wizard
- State persistence on navigation away

**Project Status State Machine:**
```
DRAFT → ESTIMATION_IN_PROGRESS → BASELINE_PENDING_APPROVAL → BASELINE_APPROVED
→ RFP_DRAFT → RFP_PUBLISHED → QUOTES_RECEIVED → VENDOR_SELECTED → CONTRACT_PREPARATION
```

### User Roles & Permissions

**Bank User:**
- Create projects
- Complete estimation wizard
- Submit baselines for approval
- Cannot approve own baselines
- Publish RFP after approval
- Select vendor

**Bank Executive:**
- All bank user permissions
- Can approve executive stage
- Cannot approve technical stage (requires architect)

**Architect:**
- Can approve technical stage
- Cannot approve executive stage

**Admin:**
- Can approve any stage
- Full access

---

## Testing Strategy

### Unit Tests
- Wizard step validation
- State transitions
- Approval actions
- AI analysis scoring logic

### Integration Tests
- End-to-end estimation workflow
- Approval flow with multiple users
- RFP publishing to supplier notification
- Vendor comparison and selection

### UI Tests
- Wizard navigation
- Form validation
- Progress indicator updates
- Responsive design

### User Acceptance Tests
- Complete workflow: Create project → Estimate → Approve → Publish → Compare → Select
- Approval workflow with architect + executive
- Draft saving and restoration
- Error handling (AI failure, network issues)

---

## Success Criteria

1. Bank users can complete project estimation in <10 minutes via guided 6-step wizard
2. 100% of baselines require two-stage approval before RFP publishing (enforced by system)
3. RFP publishing completion rate >95% (measure drop-off at each step)
4. Vendor comparison displays AI analysis for all quotations within 15 seconds of page load
5. Project Detail page correctly displays workflow stage with <1 second page load time
6. Visual progress indicators accurately reflect current stage in 100% of cases
7. Draft saving and restoration works for RFP wizard with <500ms save time
8. Email notifications deliver within 30 seconds 99.5% of the time
9. Mobile-responsive design passes on all breakpoint tests (desktop, tablet, mobile)
10. AI analysis automatically runs on page load with fallback if service unavailable

---

---

## Section 6: AI Integration Architecture

### AI Service Provider
**Current Implementation:** Local Omlx service running Qwen3.5-9B-MLX-4bit model
**Configuration:** `AI_BASE_URL=http://127.0.0.1:8000/v1`
**Fallback:** Rule-based calculation when AI service unavailable

### Cost Estimation Algorithm

**Request Payload:**
```json
{
  "project_type": "credit_card",
  "volume_metrics": {
    "cards": 1000000,
    "countries": 5,
    "transactions": 50000
  },
  "features": ["card_issuance", "pin_management"],
  "customizations": [
    {"type": "loyalty_program", "complexity": "medium"}
  ]
}
```

**Response Structure:**
```json
{
  "estimated_cost": 1450000,
  "confidence_level": "high",
  "duration_weeks": 48,
  "effort_hours": 9667,
  "breakdown": {
    "hardware": 287500,
    "software": 402500,
    "customization": 320000,
    "implementation": 287500,
    "other": 152500
  },
  "key_risk_factors": [
    "High transaction volume requires significant scaling"
  ],
  "assumptions": [
    "Standard integration with existing core banking"
  ]
}
```

**Confidence Level Calculation:**
- HIGH (85-100%): All metrics within normal ranges, complete data
- MEDIUM (60-84%): Some metrics at range edges, partial data
- LOW (<60%): Metrics outside normal ranges, incomplete data

**Fallback Behavior:**
When AI service is unavailable or returns error:
1. Show user message: "Using standard calculation method"
2. Apply rule-based formula: `base_cost + (volume_multiplier * volume) + (feature_count * feature_cost)`
3. Set confidence to "LOW"
4. Log error for investigation

**Data Privacy:**
- No sensitive customer data sent to AI
- Volume metrics aggregated before transmission
- Anonymized project context only

### Vendor Analysis Algorithm

**Request Payload:**
```json
{
  "quotation_id": 123,
  "baseline_id": 456,
  "project_requirements": {
    "features": ["card_issuance", "mobile_app"],
    "customizations": ["loyalty_program"]
  }
}
```

**Response Structure:**
```json
{
  "technical_score": 92,
  "commercial_score": 88,
  "overall_score": 90,
  "recommendation": "recommended",
  "risk_level": "low",
  "total_price_vs_baseline": "within",
  "variance_percentage": 2.3,
  "risk_factors": [],
  "price_anomalies": [],
  "missing_items": [],
  "negotiation_tips": [
    "Could request 42-week timeline to match baseline"
  ]
}
```

**Scoring Logic:**
- Technical Score: `(feature_coverage * 0.4) + (capability_match * 0.3) + (experience_score * 0.3)`
- Commercial Score: `(price_competitiveness * 0.5) + (payment_terms * 0.3) + (support_included * 0.2)`
- Overall Score: `(technical_score * 0.6) + (commercial_score * 0.4)`

---

## Section 7: State Machine & Transitions

### Complete State Definition

```
States:
├─ DRAFT                        (Initial state)
├─ ESTIMATION_IN_PROGRESS       (User in wizard)
├─ ESTIMATION_COMPLETED         (Wizard finished, not submitted)
├─ BASELINE_PENDING_TECHNICAL   (Submitted, awaiting technical review)
├─ BASELINE_PENDING_EXECUTIVE   (Technical approved, awaiting executive)
├─ BASELINE_CHANGES_REQUESTED   (Sent back for revision)
├─ BASELINE_APPROVED            (Both approvals complete)
├─ BASELINE_REJECTED            (Rejected by any approver)
├─ RFP_DRAFT                    (RFP wizard in progress)
├─ RFP_PUBLISHED               (Sent to suppliers)
├─ RFP_CLOSED                  (Deadline passed, not extended)
├─ QUOTES_RECEIVED             (≥1 quotation submitted)
├─ VENDOR_SELECTED             (Winner chosen)
└─ CONTRACT_PREPARATION         (Post-selection activities)
```

### State Transitions

| From State | To State | Trigger | Conditions |
|------------|----------|---------|------------|
| DRAFT | ESTIMATION_IN_PROGRESS | User clicks "Start Estimation" | User has edit permission |
| ESTIMATION_IN_PROGRESS | ESTIMATION_COMPLETED | User completes Step 6 | All required fields valid |
| ESTIMATION_COMPLETED | BASELINE_PENDING_TECHNICAL | User submits baseline | Baseline data valid |
| BASELINE_PENDING_TECHNICAL | BASELINE_PENDING_EXECUTIVE | Technical approver approves | Technical approval recorded |
| BASELINE_PENDING_TECHNICAL | BASELINE_CHANGES_REQUESTED | Technical approver requests changes | Change details provided |
| BASELINE_PENDING_TECHNICAL | BASELINE_REJECTED | Technical approver rejects | Rejection reason provided |
| BASELINE_PENDING_EXECUTIVE | BASELINE_APPROVED | Executive approver approves | Executive approval recorded |
| BASELINE_PENDING_EXECUTIVE | BASELINE_CHANGES_REQUESTED | Executive approver requests changes | Change details provided |
| BASELINE_PENDING_EXECUTIVE | BASELINE_REJECTED | Executive approver rejects | Rejection reason provided |
| BASELINE_CHANGES_REQUESTED | BASELINE_PENDING_TECHNICAL | Creator resubmits | Changes addressed |
| BASELINE_APPROVED | RFP_DRAFT | User starts RFP wizard | User has permission |
| RFP_DRAFT | RFP_PUBLISHED | User publishes RFP | ≥1 supplier selected |
| RFP_DRAFT | BASELINE_APPROVED | User cancels wizard | Draft saved |
| RFP_PUBLISHED | QUOTES_RECEIVED | Vendor submits quotation | First quote received |
| RFP_PUBLISHED | RFP_CLOSED | Deadline passes | No extension requested |
| RFP_CLOSED | RFP_PUBLISHED | User extends deadline | Extension approved |
| QUOTES_RECEIVED | VENDOR_SELECTED | User selects vendor | Justification provided |
| VENDOR_SELECTED | CONTRACT_PREPARATION | Selection confirmed | Automatic transition |

### State Re-entrancy Rules
- User can have only ONE active baseline per project
- Previous baseline becomes read-only when new one submitted
- RFP can be extended multiple times before deadline
- Vendor selection can be changed within 24 hours of initial selection

### Edge Case Handling

**Scenario: Approver is also the creator**
- System prevents self-approval
- Show message: "You cannot approve your own baseline"
- Escalate to admin if no other approver available

**Scenario: Technical approves, Executive rejects**
- Baseline returns to creator with executive comments
- Technical approval remains valid (no need to re-approve technical if resubmitted quickly)
- If resubmission >7 days later, technical re-approval required

**Scenario: No architect available**
- Admin receives notification after 24 hours
- Admin can delegate temporary approval authority
- Approval is marked as "delegated" in audit trail

**Scenario: No vendors respond by deadline**
- Auto-extend deadline by 14 days
- Notify project owner and admin
- After second deadline, allow manual RFP closure

**Scenario: Vendor submits quote after deadline**
- Mark quote as "late" in system
- Allow buyer to review or reject
- Rejection reason: "Submitted after deadline"

**Scenario: All vendors decline RFP**
- Notify project owner and admin
- Option to publish new RFP with different suppliers
- Archive original RFP as "unsuccessful"

---

## Section 8: Validation Rules

### Field Validation Matrix

| Field | Type | Required | Min | Max | Format | Error Message |
|-------|------|----------|-----|-----|--------|---------------|
| project_type | enum | Yes | - | - | credit_card\|digital_wallet\|... | Project type is required |
| primary_objective | enum | Yes | - | - | new_market\|replace_legacy\|... | Objective is required |
| target_timeline | date | Yes | Today | +5 years | YYYY-MM-DD | Timeline must be future date |
| cards | integer | No | 10,000 | 100,000,000 | Number | Must be 10K-100M |
| countries | integer | No | 1 | 50 | Number | Must be 1-50 |
| transactions | integer | No | 1,000 | 10,000,000 | Number | Must be 1K-10M |
| features | array | No | 0 | 20 | strings | Max 20 features |
| customization_name | string | Yes* | 2 | 100 | Text | Customization name required |
| complexity | enum | Yes* | - | - | low\|medium\|high | Complexity required |
| rfp_suppliers | array | Yes | 1 | 8 | user_ids | Select 1-8 suppliers |
| submission_deadline | date | Yes | +7 days | +180 days | YYYY-MM-DD | Must be 7-180 days from now |
| questions_deadline | date | Yes | Today | submission_deadline | YYYY-MM-DD | Must be before submission deadline |
| budget_visibility | enum | Yes | - | - | exact\|range\|hidden | Visibility required |

*Required when adding customizations

### Cross-Field Validations

| Rule | Fields | Condition | Error Message |
|------|--------|-----------|---------------|
| High volume warning | cards > 10M | - | Large volume may impact cost significantly |
| Timeline complexity | (customizations > 5) AND (duration < 24 weeks) | - | Timeline may be unrealistic for this complexity |
| Supplier region | ANY supplier.region != project.region | - | Some suppliers are outside project region |
| Budget range | budget_visibility = 'range' | baseline exists | Baseline required for range calculation |

### Step Completion Validation

**Step 1 (Project Scope):**
- project_type: required
- primary_objective: required
- target_timeline: required, must be future

**Step 2 (Volume Metrics):**
- At least one volume metric must be provided
- Values must be within valid ranges

**Step 3 (Required Features):**
- No validation (features optional)

**Step 4 (Customizations):**
- No validation (customizations optional)

**Step 5 (Review):**
- No validation (review only)

**Step 6 (Save Baseline):**
- Baseline name: required
- All previous steps must be complete

**RFP Step 1:**
- Auto-populated from project data

**RFP Step 2:**
- suppliers: required, min 1, max 8

**RFP Step 3:**
- submission_deadline: required
- budget_visibility: required

**RFP Step 4:**
- All confirmation checkboxes required

---

## Section 9: Error Handling Strategy

### Error Categories

**1. Client-Side Validation Errors**
- Display inline with field
- Show in error summary at top of form
- Disable "Next" until resolved

**2. API Errors (4xx)**
- Show user-friendly message
- Provide specific action to resolve
- Log error for monitoring

**3. API Errors (5xx)**
- Show "Service temporarily unavailable"
- Offer "Retry" button
- Auto-retry for idempotent operations (max 3 attempts)

**4. Network Errors**
- Detect with timeout (30 seconds)
- Show "Connection lost" message
- Offer "Retry" and "Save as Draft" options

**5. AI Service Errors**
- Fallback to rule-based calculation
- Inform user: "Using standard calculation"
- Log error with context for investigation

**6. Concurrent Edit Errors**
- Detect optimistic locking failures
- Show: "This project was modified by another user"
- Offer "Reload" or "Override" options

### Error Recovery Procedures

**Wizard State Recovery:**
- Auto-save draft after each step completion
- On reload, restore from last saved state
- Show "Restored from draft" message

**Baseline Submission Recovery:**
- If approval request fails, queue for retry
- Show "Pending submission" status
- Allow manual retry

**RFP Publishing Recovery:**
- Transactional: All or nothing
- If partial failure, rollback and show error
- Allow retry from failed step

### User Communication

**Error Message Format:**
```
[Icon] Error Title
Description of what went wrong
[Suggested Action] [Dismiss]
```

**Example:**
```
⚠️ AI Service Unavailable
The cost estimation service is temporarily unavailable.
Your estimate has been calculated using standard pricing.
[View Breakdown] [Dismiss]
```

---

## Section 10: Notification System

### Email Templates

**1. Baseline Approval Request (to approver)**
```
Subject: Action Required: Baseline Approval for {project_name}

Dear {approver_name},

A baseline estimate has been submitted for your review.

Project: {project_name}
Customer: {customer_name}
Estimated Cost: {amount}
Duration: {duration_weeks} weeks
Confidence: {confidence_level}

[View Baseline Details]

Please review and approve, request changes, or reject by {deadline}.

This is an automated message from RFP Pricing Platform.
```

**2. Baseline Approved (to creator)**
```
Subject: Baseline Approved - {project_name}

Your baseline has been approved and you can now publish your RFP.

[Go to Project]
```

**3. Baseline Changes Requested (to creator)**
```
Subject: Baseline Revision Required - {project_name}

Your baseline requires changes before approval.

Reviewer: {approver_name}
Comments: {comments}

[View Baseline] [Make Changes]
```

**4. RFP Invitation (to suppliers)**
```
Subject: RFP Invitation: {project_name}

{customer_name} invites you to submit a proposal for {project_name}.

RFP Deadline: {deadline}
[View RFP Details]

Please respond by {response_deadline}.
```

**5. Vendor Selected (to selected vendor)**
```
Subject: Congratulations - Selected for {project_name}

Your proposal has been selected!

[View Next Steps]
```

**6. Vendor Not Selected (to others)**
```
Subject: Update on {project_name}

Thank you for your proposal. While we appreciated your submission,
we have selected another vendor for this project.

[Request Feedback] [Close]
```

### Notification Preferences

**User-Configurable:**
- Email notifications (on/off)
- Dashboard notifications (on/off)
- Reminder frequency (immediate, daily digest, weekly summary)
- SMS notifications (optional, for urgent items)

**Default Settings:**
- All notifications ON
- Immediate delivery
- No SMS unless explicitly enabled

### Failed Notification Handling

**Retry Logic:**
- Immediate retry for transient failures
- Exponential backoff: 1min, 5min, 15min, 1hr
- After 4 failures: mark as failed, alert admin

**Failed Notification Queue:**
- Store in database with status
- Admin dashboard for monitoring
- Manual retry option

### Notification Audit Trail

**Recorded For Each Notification:**
- Recipient
- Type
- Timestamp
- Status (sent/delivered/failed)
- Error details (if failed)
- Retry count

---

## Section 11: Smart Features Specifications

### Real-Time Project Type Hints
**Display:** Contextual tips based on selected project type
**Content:**
- Credit Card: "Typically includes card issuance, PIN management, statements"
- Digital Wallet: "Often includes P2P payments, QR codes, mobile app"
- Payment Gateway: "Usually requires PCI compliance, fraud detection"

### Real-Time Range Indicators
**Display:** Color-coded value indicators
**Logic:**
- Green: Within normal range for project type
- Yellow: At edge of normal range
- Red: Outside normal range

**Ranges by Project Type:**

| Project Type | Cards (Normal) | Countries (Normal) | Transactions/Day (Normal) |
|--------------|----------------|-------------------|--------------------------|
| Credit Card | 100K-5M | 1-20 | 10K-500K |
| Digital Wallet | 50K-2M | 1-10 | 5K-200K |
| Payment Gateway | 500K-20M | 5-50 | 100K-5M |
| Mobile Banking | 100K-3M | 1-15 | 20K-300K |
| Core Banking | 1M-50M | 1-50 | 500K-10M |

### Supplier Recommendations
**Algorithm:**
1. Match project type to supplier specializations
2. Filter by region
3. Sort by: (rating * 0.5) + (relevant_projects * 0.3) + (recent_success_rate * 0.2)
4. Return top 10

**Display:** Badge on supplier card: "Recommended for Credit Card projects"

### Smart Deadline Defaults
**Algorithm:**
- Base: 30 days
- Add 7 days for each customization beyond 5
- Add 14 days if >5 suppliers invited
- Cap at 90 days maximum

**Example:**
- 3 customizations, 3 suppliers: 30 days
- 8 customizations, 5 suppliers: 30 + 21 + 14 = 65 days

---

## Section 12: Draft Functionality

### Draft Storage
**Location:** Database table `rfp_drafts`
**Schema:**
```sql
CREATE TABLE rfp_drafts (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id),
    user_id INTEGER REFERENCES users(id),
    step_data JSONB,
    current_step INTEGER,
    last_saved TIMESTAMP,
    UNIQUE(project_id, user_id)
);
```

### Draft Behavior
**Auto-save:** After each completed step
**Manual save:** Via "Save as Draft" button
**Expiration:** 30 days after last save
**Restoration:** On wizard entry, if draft exists, offer to restore

**Draft Restoration Prompt:**
```
We found a draft from {X days ago}.
[Restore Draft] [Start Fresh]
```

### Estimation Wizard Draft
**Status:** NOT IMPLEMENTED (Phase 2 feature)
**Reason:** Estimation should be completed in one session for data accuracy

---

## Section 13: Performance Requirements

### Response Time Targets

| Action | Target | Maximum |
|--------|--------|---------|
| Page load (initial) | <1s | 3s |
| Wizard step navigation | <500ms | 1s |
| Form validation | <200ms | 500ms |
| AI prediction | <10s | 30s |
| Vendor analysis | <15s | 45s |
| Database query | <100ms | 500ms |
| Email send | <5s | 30s |

### Concurrent User Capacity
- Target: 100 simultaneous users
- Tested up to: 500 simultaneous users
- Degradation threshold: Graceful degradation beyond 500 users

### Data Volumes
- Projects per organization: 1,000 (typical), 10,000 (maximum)
- Baselines per project: 10 (typical), 50 (maximum)
- Quotations per project: 5 (typical), 20 (maximum)

### Browser Support
- Chrome/Edge: Latest 2 versions
- Firefox: Latest 2 versions
- Safari: Latest 2 versions
- Mobile: iOS Safari 14+, Chrome Android 90+

---

## Section 14: Mobile Design Specifications

### Breakpoints
- Desktop: ≥1024px (full layout)
- Tablet: 768px-1023px (condensed layout, single column)
- Mobile: <768px (stacked layout, bottom navigation)

### Mobile Adaptations

**Wizard Layout:**
- Progress indicator: Horizontal dots (compact)
- Form fields: Full width, larger touch targets (44px min)
- Numeric inputs: Trigger numeric keypad
- Date pickers: Native date picker

**Comparison Page:**
- Vendor rankings: Card-based vertical scroll
- Charts: Swipeable carousel
- Tables: Horizontal scroll with sticky first column

**Approval Interface:**
- Simplified view for mobile approvers
- Quick approve/reject buttons
- Detailed view on tap

---

## Section 15: Audit & Compliance

### Audit Log Entries
**Recorded Actions:**
- Project created/modified/deleted
- Baseline created/submitted/approved/rejected
- RFP published/extended/closed
- Vendor selected/changed
- User role changes

**Audit Data:**
- Timestamp
- User ID
- Action
- Entity ID
- Changes made (before/after for updates)
- IP address
- User agent

### Audit Retention
- Online: 1 year
- Archive: 7 years
- Export: Available for compliance

---

## Open Questions (Resolved)

1. ✅ **Should there be a "Save as Draft" option for the Estimation Wizard?**
   - NO: Estimation should be completed in one session for data accuracy (Phase 2 feature)

2. ✅ **Should users be able to skip steps in the Estimation Wizard?**
   - NO: Linear progression ensures complete data collection

3. ✅ **Should AI analysis be re-runnable with different parameters?**
   - YES: "Re-run Analysis" button available, versioned results stored

4. ✅ **Should there be a "Compare with Historical Benchmarks" feature during estimation?**
   - PHASE 2: Not in initial implementation

5. ✅ **Should contract preparation be a separate workflow or just a checklist?**
   - CHECKLIST: Start simple, evolve to workflow based on usage

---

## Future Enhancements

1. **Collaborative Estimation:** Multiple users can contribute to estimation
2. **Template Library:** Save estimation templates for common project types
3. **Advanced Analytics:** Historical performance tracking by vendor
4. **Negotiation Mode:** Interactive pricing negotiation with vendors
5. **Contract Generation:** Auto-generate contract from selected quote
6. **Supplier Performance Tracking:** Track vendor delivery against quote
