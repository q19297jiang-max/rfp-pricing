"""Add bank-side features

Revision ID: 2026_04_09_bank_side
Revises:
Create Date: 2026-04-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite, postgresql

# revision identifiers, used by Alembic.
revision = '2026_04_09_bank_side'
down_revision = None  # Set to previous migration ID if exists
branch_labels = None
depends_on = None


def upgrade():
    """Add bank-side features to the database."""

    # Step 1: Update users table - modify role enum
    # Note: SQLite doesn't support ALTER COLUMN directly, so we need to recreate
    # For PostgreSQL, we can use ALTER TYPE
    op.execute("UPDATE users SET role = 'sales' WHERE role NOT IN ('admin', 'sales', 'bank_user', 'bank_executive', 'finance', 'architect')")

    # Step 2: Add bank-side columns to projects table
    op.add_column('projects', sa.Column('organization_type', sa.String(20), server_default='supplier'))
    op.add_column('projects', sa.Column('published_to_suppliers', sa.Boolean(), server_default='false'))
    op.add_column('projects', sa.Column('rfp_deadline', sa.DateTime(timezone=True)))
    op.add_column('projects', sa.Column('current_baseline_id', sa.Integer()))
    op.add_column('projects', sa.Column('required_customizations', sa.JSON()))
    op.add_column('projects', sa.Column('target_budget', sa.Numeric(12, 2)))
    op.add_column('projects', sa.Column('risk_tolerance', sa.String(20)))

    # Add foreign key for current_baseline_id
    op.create_foreign_key(
        'fk_projects_current_baseline',
        'projects', 'project_baselines',
        ['current_baseline_id'], ['id']
    )

    # Step 3: Add bank-side columns to quotations table
    op.add_column('quotations', sa.Column('assessment_status', sa.String(20), server_default='pending'))
    op.add_column('quotations', sa.Column('vendor_assessment_id', sa.Integer()))
    op.add_column('quotations', sa.Column('ai_analysis', sa.JSON()))
    op.add_column('quotations', sa.Column('rank_position', sa.Integer()))

    # Add foreign key for vendor_assessment_id
    op.create_foreign_key(
        'fk_quotations_vendor_assessment',
        'quotations', 'vendor_proposal_assessments',
        ['vendor_assessment_id'], ['id']
    )

    # Step 4: Create new bank-side tables

    # ProjectBaseline table
    op.create_table(
        'project_baselines',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('version', sa.Integer(), server_default='1'),
        sa.Column('estimated_total_cost', sa.Numeric(12, 2)),
        sa.Column('estimated_customization_cost', sa.Numeric(12, 2)),
        sa.Column('estimated_effort_hours', sa.Integer()),
        sa.Column('estimated_duration_weeks', sa.Integer()),
        sa.Column('confidence_level', sa.Enum('high', 'medium', 'low', name='confidencelevelenum')),
        sa.Column('estimation_method', sa.Enum('ai_predicted', 'manual', 'hybrid', name='estimationmethodenum')),
        sa.Column('breakdown', sa.JSON()),
        sa.Column('comparable_project_ids', sa.JSON()),
        sa.Column('created_by', sa.Integer()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('approved_by', sa.Integer()),
        sa.Column('approved_at', sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_project_baselines_id', 'project_baselines', ['id'])
    op.create_index('ix_project_baselines_project_id', 'project_baselines', ['project_id'])

    # CustomizationPricingRule table
    op.create_table(
        'customization_pricing_rules',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('rule_name', sa.String(200), nullable=False),
        sa.Column('category', sa.String(100)),
        sa.Column('base_price', sa.Numeric(12, 2), nullable=False),
        sa.Column('unit', sa.String(50)),
        sa.Column('complexity_multiplier', sa.Numeric(5, 2)),
        sa.Column('effort_hours_base', sa.Integer()),
        sa.Column('description', sa.Text()),
        sa.Column('active_from', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('active_until', sa.DateTime(timezone=True)),
        sa.Column('created_by', sa.Integer()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['created_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('rule_name')
    )
    op.create_index('ix_customization_pricing_rules_id', 'customization_pricing_rules', ['id'])

    # VendorProposalAssessment table
    op.create_table(
        'vendor_proposal_assessments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('project_id', sa.Integer(), nullable=False),
        sa.Column('quotation_id', sa.Integer(), nullable=False),
        sa.Column('technical_score', sa.Integer()),
        sa.Column('commercial_score', sa.Integer()),
        sa.Column('overall_score', sa.Integer()),
        sa.Column('total_price_vs_baseline', sa.String(50)),
        sa.Column('variance_percentage', sa.Numeric(8, 2)),
        sa.Column('variance_amount', sa.Numeric(12, 2)),
        sa.Column('risk_level', sa.String(20)),
        sa.Column('risk_factors', sa.JSON()),
        sa.Column('price_anomalies', sa.JSON()),
        sa.Column('missing_items', sa.JSON()),
        sa.Column('recommendation', sa.String(50)),
        sa.Column('notes', sa.Text()),
        sa.Column('decision', sa.String(20)),
        sa.Column('assessed_by', sa.Integer()),
        sa.Column('assessment_date', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['project_id'], ['projects.id']),
        sa.ForeignKeyConstraint(['quotation_id'], ['quotations.id']),
        sa.ForeignKeyConstraint(['assessed_by'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_vendor_proposal_assessments_id', 'vendor_proposal_assessments', ['id'])
    op.create_index('ix_vendor_proposal_assessments_project_id', 'vendor_proposal_assessments', ['project_id'])

    # ProjectBenchmark table
    op.create_table(
        'project_benchmarks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('source_project_id', sa.Integer()),
        sa.Column('project_type', sa.String(100)),
        sa.Column('project_category', sa.String(100)),
        sa.Column('volume_scale', sa.String(50)),
        sa.Column('cost_range', sa.String(50)),
        sa.Column('cost_per_unit', sa.Numeric(10, 2)),
        sa.Column('customization_pct', sa.Numeric(5, 2)),
        sa.Column('duration_weeks', sa.Integer()),
        sa.Column('on_time_delivery', sa.Boolean()),
        sa.Column('outcome', sa.String(50)),
        sa.Column('lessons_learned', sa.Text()),
        sa.Column('feature_tags', sa.JSON()),
        sa.Column('tech_stack_tags', sa.JSON()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.ForeignKeyConstraint(['source_project_id'], ['projects.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_project_benchmarks_id', 'project_benchmarks', ['id'])

    # AIPredictionLog table
    op.create_table(
        'ai_prediction_logs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('prediction_type', sa.String(50)),
        sa.Column('input_data', sa.JSON()),
        sa.Column('prediction_result', sa.JSON()),
        sa.Column('model_version', sa.String(50)),
        sa.Column('confidence_score', sa.Numeric(5, 2)),
        sa.Column('actual_outcome', sa.JSON()),
        sa.Column('accuracy_score', sa.Numeric(5, 2)),
        sa.Column('feedback_from', sa.Integer()),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('outcome_recorded_at', sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(['feedback_from'], ['users.id']),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_ai_prediction_logs_id', 'ai_prediction_logs', ['id'])


def downgrade():
    """Rollback bank-side features."""

    # Drop new tables
    op.drop_table('ai_prediction_logs')
    op.drop_table('project_benchmarks')
    op.drop_table('vendor_proposal_assessments')
    op.drop_table('customization_pricing_rules')
    op.drop_table('project_baselines')

    # Remove bank-side columns from quotations
    op.drop_constraint('fk_quotations_vendor_assessment', 'quotations', type_='foreignkey')
    op.drop_column('quotations', 'rank_position')
    op.drop_column('quotations', 'ai_analysis')
    op.drop_column('quotations', 'vendor_assessment_id')
    op.drop_column('quotations', 'assessment_status')

    # Remove bank-side columns from projects
    op.drop_constraint('fk_projects_current_baseline', 'projects', type_='foreignkey')
    op.drop_column('projects', 'risk_tolerance')
    op.drop_column('projects', 'target_budget')
    op.drop_column('projects', 'required_customizations')
    op.drop_column('projects', 'current_baseline_id')
    op.drop_column('projects', 'rfp_deadline')
    op.drop_column('projects', 'published_to_suppliers')
    op.drop_column('projects', 'organization_type')
