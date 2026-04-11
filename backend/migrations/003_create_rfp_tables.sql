-- Migration: Create RFP-related tables
-- Date: 2026-04-10
-- Description: Creates tables for RFP invitations, documents, and drafts

-- RFP Invitations table
-- Tracks which suppliers were invited to submit quotations
CREATE TABLE IF NOT EXISTS rfp_invitations (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    supplier_id INTEGER NOT NULL REFERENCES users(id),
    invitation_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    viewed_date TIMESTAMP,
    status VARCHAR(20) DEFAULT 'pending', -- 'pending', 'viewed', 'accepted', 'declined'
    questions TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, supplier_id)
);

-- RFP Documents table
-- Tracks documents attached to RFPs
CREATE TABLE IF NOT EXISTS rfp_documents (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    document_type VARCHAR(50), -- 'requirements', 'specifications', 'custom', 'nda'
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NOT NULL,
    file_size BIGINT,
    mime_type VARCHAR(100),
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    uploaded_by INTEGER REFERENCES users(id)
);

-- RFP Drafts table
-- Saves draft state of RFP publishing wizard
-- Note: SQLite doesn't support INTERVAL in DEFAULT, expires_at will be set in application
CREATE TABLE IF NOT EXISTS rfp_drafts (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id),
    step_data JSONB NOT NULL DEFAULT '{}',
    current_step INTEGER DEFAULT 1,
    last_saved TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP, -- Set by application to 30 days from last_saved
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(project_id, user_id)
);

-- Create indexes
CREATE INDEX IF NOT EXISTS idx_rfp_invitations_project ON rfp_invitations(project_id);
CREATE INDEX IF NOT EXISTS idx_rfp_invitations_supplier ON rfp_invitations(supplier_id);
CREATE INDEX IF NOT EXISTS idx_rfp_invitations_status ON rfp_invitations(status);

CREATE INDEX IF NOT EXISTS idx_rfp_documents_project ON rfp_documents(project_id);
CREATE INDEX IF NOT EXISTS idx_rfp_documents_type ON rfp_documents(document_type);

CREATE INDEX IF NOT EXISTS idx_rfp_drafts_project ON rfp_drafts(project_id);
CREATE INDEX IF NOT EXISTS idx_rfp_drafts_user ON rfp_drafts(user_id);
CREATE INDEX IF NOT EXISTS idx_rfp_drafts_expires ON rfp_drafts(expires_at);

-- Table documentation:
-- rfp_invitations: Tracks suppliers invited to submit quotations for an RFP
-- rfp_documents: Documents attached to RFPs (requirements, specs, custom files)
-- rfp_drafts: Draft state of RFP publishing wizard, expires after 30 days
-- rfp_invitations.status: Invitation status (pending, viewed, accepted, declined)
-- rfp_documents.document_type: Type of document (requirements, specifications, custom, nda)
-- rfp_drafts.step_data: JSON data containing wizard state for each step
-- rfp_drafts.expires_at: Draft expiration date (30 days from last save, set by application)
