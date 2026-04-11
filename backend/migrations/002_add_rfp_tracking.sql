-- Migration: Add RFP tracking to projects table
-- Date: 2026-04-10
-- Description: Adds fields for tracking RFP publishing workflow
-- Note: rfp_deadline may already exist as DATETIME, we'll add the other columns

-- The following columns need to be added:
-- rfp_questions_deadline, rfp_decision_date, rfp_budget_visibility,
-- rfp_status, selected_vendor_id, vendor_selection_date, vendor_selection_justification

-- Add remaining RFP tracking columns
ALTER TABLE projects ADD COLUMN rfp_questions_deadline DATE;

ALTER TABLE projects ADD COLUMN rfp_decision_date DATE;

ALTER TABLE projects ADD COLUMN rfp_budget_visibility VARCHAR(20) DEFAULT 'hidden';

ALTER TABLE projects ADD COLUMN rfp_status VARCHAR(30) DEFAULT 'draft';

ALTER TABLE projects ADD COLUMN selected_vendor_id INTEGER REFERENCES users(id);

ALTER TABLE projects ADD COLUMN vendor_selection_date TIMESTAMP;

ALTER TABLE projects ADD COLUMN vendor_selection_justification TEXT;

-- Create indexes for RFP queries
CREATE INDEX IF NOT EXISTS idx_projects_rfp_status ON projects(rfp_status);
CREATE INDEX IF NOT EXISTS idx_projects_rfp_deadline ON projects(rfp_deadline);
CREATE INDEX IF NOT EXISTS idx_projects_selected_vendor ON projects(selected_vendor_id);

-- Column documentation:
-- rfp_deadline: Deadline for vendors to submit quotations
-- rfp_questions_deadline: Deadline for vendors to submit questions about the RFP
-- rfp_decision_date: Expected date when vendor selection will be made
-- rfp_budget_visibility: How budget is shown to vendors (exact, range, hidden)
-- rfp_status: RFP publication status (draft, published, closed)
-- selected_vendor_id: Vendor selected for the project (after comparison)
