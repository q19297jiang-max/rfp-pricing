# Implementation Plan: Bank-Side Workflow Redesign

**Based on:** [Design Specification](../specs/2026-04-10--bank-side-workflow-redesign.md)
**Date:** 2026-04-10
**Status:** Ready for Implementation
**Estimated Duration:** 6-8 weeks

---

## Overview

This implementation plan covers the complete redesign of bank-side workflows for the RFP Pricing Platform, transforming single-page features into integrated, multi-step workflows that guide users through the complete RFP lifecycle.

**Scope:**
- 6-step AI Estimation Wizard
- Two-stage baseline approval workflow
- 4-step RFP Publishing Wizard
- Enhanced Vendor Comparison page with AI analysis
- Project Detail page redesign as workflow hub

**Out of Scope:**
- Contract preparation workflow (Phase 2)
- Historical benchmark comparison during estimation (Phase 2)
- Collaborative estimation (Phase 2)
- Template library (Phase 2)

---

## Implementation Phases

### Phase 1: Foundation (Week 1-2)
**Goal:** Set up infrastructure and data models

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 1.1 Database schema migration | Backend | 3 | None |
| 1.2 Create approval models | Backend | 2 | 1.1 |
| 1.3 Create RFP tracking models | Backend | 2 | 1.1 |
| 1.4 Update Project model fields | Backend | 1 | 1.1 |
| 1.5 API authentication & permissions | Backend | 2 | 1.2, 1.3 |
| 1.6 State machine implementation | Backend | 3 | 1.2, 1.3 |

**Deliverables:**
- Migrated database with approval tracking
- New API endpoints for approvals
- State machine service
- Updated permissions system

---

### Phase 2: Estimation Wizard (Week 2-4)
**Goal:** Build 6-step estimation wizard

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 2.1 Wizard container component | Frontend | 2 | 1.6 |
| 2.2 Step 1: Project Scope | Frontend | 2 | 2.1 |
| 2.3 Step 2: Volume Metrics | Frontend | 2 | 2.1 |
| 2.4 Step 3: Required Features | Frontend | 3 | 2.1 |
| 2.5 Step 4: Customizations | Frontend | 3 | 2.1 |
| 2.5a Customization pricing API | Backend | 2 | 1.2 |
| 2.6 Step 5: Review Estimate | Frontend | 3 | 2.2-2.5 |
| 2.7 Step 6: Save Baseline | Frontend | 2 | 2.6 |
| 2.8 Wizard state persistence | Frontend | 2 | 2.1 |
| 2.9 AI integration & fallback | Backend | 3 | 1.6 |
| 2.10 Validation implementation | Both | 2 | 2.2-2.7 |

**Deliverables:**
- Complete 6-step estimation wizard
- AI integration with fallback
- All validations implemented
- State persistence

---

### Phase 3: Approval Workflow (Week 4-5)
**Goal:** Implement two-stage approval system

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 3.1 Approval card component | Frontend | 3 | 2.7 |
| 3.2 Technical approval UI | Frontend | 2 | 3.1 |
| 3.3 Executive approval UI | Frontend | 2 | 3.1 |
| 3.4 Approval API endpoints | Backend | 3 | 1.5 |
| 3.5 Notification service | Backend | 3 | 3.4 |
| 3.6 Email templates | Backend | 2 | 3.5 |
| 3.7 Approval state transitions | Backend | 2 | 3.4 |
| 3.8 Conflict of interest prevention | Backend | 1 | 3.4 |
| 3.9 Escalation handling | Backend | 2 | 3.4 |

**Deliverables:**
- Two-stage approval interface
- Approval API endpoints
- Email notification system
- Conflict prevention and escalation

---

### Phase 4: Project Detail Redesign (Week 5)
**Goal:** Transform Project Detail into workflow hub

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 4.1 Workflow progress indicator | Frontend | 2 | 3.7 |
| 4.2 Next Actions card | Frontend | 2 | 4.1 |
| 4.3 Baselines section redesign | Frontend | 3 | 3.1 |
| 4.4 RFP Status section | Frontend | 2 | 4.1 |
| 4.5 Activity feed | Frontend | 2 | 1.4 |
| 4.6 Responsive layout | Frontend | 2 | 4.1-4.5 |

**Deliverables:**
- Redesigned Project Detail page
- Workflow progress indicator
- Dynamic action cards
- Activity feed

---

### Phase 5: RFP Publishing Wizard (Week 5-6)
**Goal:** Build 4-step RFP publishing wizard

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 5.1 Wizard container component | Frontend | 2 | 4.3 |
| 5.2 Step 1: Review Requirements | Frontend | 2 | 5.1 |
| 5.3 Step 2: Select Suppliers | Frontend | 3 | 5.1 |
| 5.4 Supplier search & filters | Frontend | 2 | 5.3 |
| 5.5 Step 3: Configure RFP | Frontend | 2 | 5.1 |
| 5.6 Document upload API | Backend | 2 | 1.4 |
| 5.7 Step 4: Preview & Publish | Frontend | 2 | 5.2-5.6 |
| 5.8 Draft functionality | Backend | 2 | 5.1 |
| 5.9 Publish API | Backend | 3 | 5.8 |
| 5.10 Supplier notifications | Backend | 2 | 5.9 |

**Deliverables:**
- Complete 4-step RFP wizard
- Draft functionality
- Document upload system
- Supplier notification system

---

### Phase 6: Vendor Comparison (Week 6-7)
**Goal:** Enhance vendor comparison page

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 6.1 Page layout redesign | Frontend | 3 | 5.10 |
| 6.2 Vendor rankings table | Frontend | 2 | 6.1 |
| 6.3 Price comparison chart | Frontend | 2 | 6.1 |
| 6.4 AI Analysis panel | Frontend | 3 | 6.1 |
| 6.5 Feature comparison matrix | Frontend | 2 | 6.1 |
| 6.6 Detailed breakdown table | Frontend | 2 | 6.1 |
| 6.7 Vendor selection form | Frontend | 2 | 6.2 |
| 6.8 AI analysis API | Backend | 3 | 2.9 |
| 6.9 Batch analysis endpoint | Backend | 2 | 6.8 |
| 6.10 Vendor selection API | Backend | 2 | 6.9 |

**Deliverables:**
- Enhanced comparison page
- AI analysis integration
- Vendor selection system

---

### Phase 7: Integration & Testing (Week 7-8)
**Goal:** End-to-end integration and testing

| Task | Owner | Days | Dependencies |
|------|-------|------|--------------|
| 7.1 End-to-end workflow testing | QA | 3 | All |
| 7.2 Performance testing | QA | 2 | All |
| 7.3 Mobile responsiveness testing | QA | 2 | All |
| 7.4 Accessibility testing | QA | 1 | All |
| 7.5 Bug fixes | Both | 3 | 7.1-7.4 |
| 7.6 Documentation | Tech Writer | 3 | All |
| 7.7 Deployment preparation | DevOps | 2 | 7.5 |

**Deliverables:**
- Tested and approved features
- Bug fixes implemented
- User documentation
- Deployment ready

---

## Critical Files to Create

### Frontend Components

```
frontend/src/components/workflow/
├── WorkflowProgressIndicator.tsx           # NEW
├── WizardContainer.tsx                      # NEW (base for all wizards)
└── ApprovalCard.tsx                         # NEW

frontend/src/components/estimation/
├── EstimationWizard.tsx                    # NEW (main container)
├── Step1_ProjectScope.tsx                  # NEW
├── Step2_VolumeMetrics.tsx                 # NEW
├── Step3_RequiredFeatures.tsx              # NEW
├── Step4_Customizations.tsx                # NEW
├── Step5_ReviewEstimate.tsx                # NEW
└── Step6_SaveBaseline.tsx                  # NEW

frontend/src/components/approval/
├── TechnicalApprovalForm.tsx                # NEW
├── ExecutiveApprovalForm.tsx                # NEW
└── ApprovalStatusBadge.tsx                  # NEW

frontend/src/components/rfp/
├── RfpPublishingWizard.tsx                 # NEW (main container)
├── RfpStep1_ReviewRequirements.tsx         # NEW
├── RfpStep2_SelectSuppliers.tsx             # NEW
├── RfpStep3_ConfigureRfp.tsx               # NEW
├── RfpStep4_PreviewPublish.tsx             # NEW
├── SupplierCard.tsx                        # NEW
└── DraftIndicator.tsx                      # NEW

frontend/src/components/comparison/
├── VendorRankingsTable.tsx                 # ENHANCE (existing)
├── AIAnalysisPanel.tsx                     # NEW
├── FeatureComparisonMatrix.tsx             # NEW
├── PriceComparisonChart.tsx                # NEW
└── VendorSelectionForm.tsx                 # NEW

frontend/src/pages/
├── ProjectDetailPage.tsx                   # MODIFY (major redesign)
├── ProjectEstimationPage.tsx               # REPLACE with wizard
└── VendorComparisonPage.tsx                # ENHANCE (existing)
```

### Backend Files

```
backend/app/services/
├── approval_service.py                      # NEW
├── state_machine_service.py                 # NEW
├── notification_service.py                  # NEW
├── draft_service.py                         # NEW
└── validation_service.py                    # NEW

backend/app/api/
├── approvals.py                             # NEW
└── rfp_publishing.py                        # NEW

backend/app/models/
├── approval.py                              # NEW (extend baseline)
├── rfp_invitation.py                        # NEW
└── rfp_document.py                          # NEW
```

---

## Database Migration Scripts

```sql
-- Migration: 001_add_approval_tracking.sql
-- Run this first
ALTER TABLE project_baselines ADD COLUMN approval_stage VARCHAR(20);
ALTER TABLE project_baselines ADD COLUMN approval_status VARCHAR(20) DEFAULT 'pending';
ALTER TABLE project_baselines ADD COLUMN technical_approver_id INTEGER;
ALTER TABLE project_baselines ADD COLUMN technical_approval_date TIMESTAMP;
ALTER TABLE project_baselines ADD COLUMN technical_comments TEXT;
ALTER TABLE project_baselines ADD COLUMN executive_approver_id INTEGER;
ALTER TABLE project_baselines ADD COLUMN executive_approval_date TIMESTAMP;
ALTER TABLE project_baselines ADD COLUMN executive_comments TEXT;
ALTER TABLE project_baselines ADD COLUMN change_request_details TEXT;

-- Migration: 002_add_rfp_tracking.sql
-- Run this second
ALTER TABLE projects ADD COLUMN rfp_deadline DATE;
ALTER TABLE projects ADD COLUMN rfp_questions_deadline DATE;
ALTER TABLE projects ADD COLUMN rfp_decision_date DATE;
ALTER TABLE projects ADD COLUMN rfp_budget_visibility VARCHAR(20) DEFAULT 'hidden';
ALTER TABLE projects ADD COLUMN rfp_status VARCHAR(30) DEFAULT 'draft';
ALTER TABLE projects ADD COLUMN selected_vendor_id INTEGER;
ALTER TABLE projects ADD COLUMN vendor_selection_date TIMESTAMP;
ALTER TABLE projects ADD COLUMN vendor_selection_justification TEXT;

-- Migration: 003_create_rfp_tables.sql
-- Run this third
CREATE TABLE rfp_invitations (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    supplier_id INTEGER REFERENCES users(id),
    invitation_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    viewed_date TIMESTAMP,
    status VARCHAR(20) DEFAULT 'pending',
    questions TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, supplier_id)
);

CREATE INDEX idx_rfp_invitations_project ON rfp_invitations(project_id);
CREATE INDEX idx_rfp_invitations_supplier ON rfp_invitations(supplier_id);

CREATE TABLE rfp_documents (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    document_type VARCHAR(50),
    file_name VARCHAR(255),
    file_path VARCHAR(500),
    file_size BIGINT,
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_rfp_documents_project ON rfp_documents(project_id);

CREATE TABLE rfp_drafts (
    id SERIAL PRIMARY KEY,
    project_id INTEGER REFERENCES projects(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id),
    step_data JSONB,
    current_step INTEGER DEFAULT 1,
    last_saved TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP DEFAULT (CURRENT_TIMESTAMP + INTERVAL '30 days'),
    UNIQUE(project_id, user_id)
);

CREATE INDEX idx_rfp_drafts_project ON rfp_drafts(project_id);
```

---

## API Endpoints to Implement

### Approval Endpoints

```
POST   /api/v1/projects/{id}/baselines/{baseline_id}/submit
POST   /api/v1/projects/{id}/baselines/{baseline_id}/approve
       Body: { stage: 'technical'|'executive', comments: string }
POST   /api/v1/projects/{id}/baselines/{baseline_id}/reject
       Body: { stage: 'technical'|'executive', reason: string }
POST   /api/v1/projects/{id}/baselines/{baseline_id}/request-changes
       Body: { stage: 'technical'|'executive', changes: string }
GET    /api/v1/projects/{id}/baselines/{baseline_id}/approval-history
```

### RFP Publishing Endpoints

```
GET    /api/v1/projects/{id}/rfp/draft
POST   /api/v1/projects/{id}/rfp/draft
       Body: { step: number, data: object }
PUT    /api/v1/projects/{id}/rfp/draft
       Body: { step: number, data: object }
POST   /api/v1/projects/{id}/rfp/publish
       Body: { suppliers: number[], deadline: date, settings: object }
PUT    /api/v1/projects/{id}/rfp/extend-deadline
       Body: { new_deadline: date, reason: string }
POST   /api/v1/projects/{id}/rfp/add-suppliers
       Body: { supplier_ids: number[] }
GET    /api/v1/projects/{id}/rfp/status
```

### Vendor Comparison Endpoints

```
POST   /api/v1/projects/{id}/quotations/analyze-batch
GET    /api/v1/projects/{id}/quotations/comparison-data
POST   /api/v1/projects/{id}/quotations/select-vendor
       Body: { quotation_id: number, justification: string }
GET    /api/v1/projects/{id}/quotations/{quotation_id}/analysis
```

---

## Testing Strategy

### Unit Tests

**Backend:**
```python
# tests/services/test_approval_service.py
test_submit_baseline_for_approval()
test_technical_approval()
test_executive_approval()
test_reject_baseline()
test_request_changes()
test_self_approval_prevented()

# tests/services/test_state_machine.py
test_state_transitions()
test_invalid_transition_blocked()
test_baseline_resubmission()

# tests/services/test_notification_service.py
test_approval_email_sent()
test_reminder_email_sent()
test_vendor_invitation_sent()

# tests/api/test_approvals.py
test_submit_approval()
test_approve_baseline()
test_reject_baseline()
test_unauthorized_user_blocked()

# tests/api/test_rfp_publishing.py
test_create_draft()
test_update_draft()
test_publish_rfp()
test_extend_deadline()
```

**Frontend:**
```typescript
// components/estimation/Step2_VolumeMetrics.test.tsx
describe('VolumeMetrics Step', () => {
  it('validates input ranges', () => {});
  it('shows warnings for high values', () => {});
  it('formats numbers with commas', () => {});
});

// components/approval/ApprovalCard.test.tsx
describe('ApprovalCard', () => {
  it('displays pending approval', () => {});
  it('shows approve/reject buttons for approvers', () => {});
  it('hides buttons for non-approvers', () => {});
});

// components/rfp/RfpPublishingWizard.test.tsx
describe('RFP Publishing Wizard', () => {
  it('saves draft after each step', () => {});
  it('restores from draft on load', () => {});
  it('validates supplier selection', () => {});
});
```

### Integration Tests

```python
# tests/integration/test_estimation_workflow.py
def test_complete_estimation_workflow():
    # Create project
    # Complete all 6 steps
    # Save baseline
    # Verify baseline created

# tests/integration/test_approval_workflow.py
def test_two_stage_approval():
    # Create baseline
    # Technical approval
    # Executive approval
    # Verify RFP can be published

# tests/integration/test_rfp_publishing_workflow.py
def test_rfp_publishing():
    # Approved baseline
    # Complete RFP wizard
    # Publish
    # Verify suppliers notified
```

### End-to-End Tests

```python
# tests/e2e/test_complete_bank_user_journey.py
def test_bank_user_creates_project_and_selects_vendor():
    # Login as bank_user
    # Create project
    # Complete estimation
    # Get approvals
    # Publish RFP
    # Wait for quotes (mock)
    # Compare vendors
    # Select winner
```

---

## Risk Mitigation

| Risk | Impact | Probability | Mitigation |
|------|--------|-------------|------------|
| AI service unavailable | High | Medium | Fallback to rule-based calculation |
| Approval bottlenecks | Medium | High | Escalation after 24 hours, admin override |
| Database migration fails | High | Low | Rollback plan, test migrations on staging |
| Mobile UX issues | Medium | Medium | Mobile-first testing, responsive design review |
| Performance degradation | High | Low | Load testing, performance monitoring |
| Email delivery failures | Medium | Low | Retry logic, failed notification queue |

---

## Rollout Plan

### Week 1: Internal Testing
- Deploy to staging environment
- Run full test suite
- Fix critical bugs

### Week 2: Beta Testing
- Select 5 pilot users
- Gather feedback
- Fix reported issues

### Week 3: Gradual Rollout
- Enable for 25% of users
- Monitor metrics
- Expand to 50%, then 100%

---

## Success Metrics

### User Engagement
- 80% of projects complete estimation wizard
- <10% drop-off at each wizard step
- 95% approval response rate within 48 hours

### Technical Performance
- Page load <1s (95th percentile)
- AI prediction <10s (95th percentile)
- 99.9% API uptime

### Business Outcomes
- Time from project creation to RFP publish reduced by 40%
- Vendor selection time reduced by 50%
- User satisfaction score >4.0/5.0

---

## Next Steps

1. **Setup:** Create feature branch `bank-side-workflow-redesign`
2. **Database:** Run migration scripts on staging
3. **Backend:** Implement Phase 1 (Foundation)
4. **Frontend:** Implement Phase 2 (Estimation Wizard)
5. **Testing:** Continuous testing throughout
6. **Deployment:** Follow rollout plan

---

## Dependencies

### External Services
- Omlx AI service: http://127.0.0.1:8000/v1
- Email service: (to be configured)

### Internal Services
- Existing AI infrastructure
- Existing user management
- Existing project management

### Blocked By
- None (greenfield work)

---

## Open Items

1. Email service provider selection
2. Document storage backend (S3 vs local)
3. Production AI model configuration
4. User training materials
5. Support documentation

---

*Last updated: 2026-04-10*
*Owner: Development Team*
*Status: Ready to Start*
