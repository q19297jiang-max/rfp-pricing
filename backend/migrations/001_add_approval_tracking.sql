-- Migration: Add approval tracking to project_baselines
-- Date: 2026-04-10
-- Description: Adds two-stage approval workflow for cost baselines
-- Note: Since columns may already exist from partial migration, we use safe approach

-- The following columns should exist (added in previous partial run):
-- approval_stage, approval_status, technical_approver_id, technical_approval_date,
-- technical_comments, executive_approver_id, executive_approval_date,
-- executive_comments, change_request_details

-- Create indexes for approval queries (safe - IF NOT EXISTS)
CREATE INDEX IF NOT EXISTS idx_baselines_approval_stage ON project_baselines(approval_stage);
CREATE INDEX IF NOT EXISTS idx_baselines_approval_status ON project_baselines(approval_status);
CREATE INDEX IF NOT EXISTS idx_baselines_technical_approver ON project_baselines(technical_approver_id);
CREATE INDEX IF NOT EXISTS idx_baselines_executive_approver ON project_baselines(executive_approver_id);

-- Column documentation:
-- approval_stage: Current approval stage (technical, executive, approved, rejected, changes_requested)
-- approval_status: Approval status for current stage (pending, approved, rejected, changes_requested)
-- technical_approver_id: User who performed technical review (architect role)
-- executive_approver_id: User who performed executive approval (bank_executive role)
