"""Initialize database with sample data."""
import os
import sys
import secrets
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import bcrypt
from datetime import UTC, datetime, timedelta

# Add parent directory to path
sys.path.append('.')

from app.models import (
    Base, User, PricingCategory, PricingItem, MarginRule,
    Project, Document, Quotation, QuotationLineItem,
    ProjectStatusEnum, CostTypeEnum, RoleEnum,
)
from app.models.bank_side import ProjectBaseline, RfpDraft, RfpInvitation
from app.core.config import settings


def get_password_hash(password: str) -> str:
    """Hash a password using bcrypt directly."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


def _demo_password(env_var: str, username: str) -> str:
    """Read demo password from env var, or generate + print a random one."""
    pwd = os.environ.get(env_var, "")
    if not pwd:
        pwd = secrets.token_urlsafe(12)
        print(f"  {username:<12} password (auto-generated): {pwd}  [set {env_var} to fix this]")
    return pwd


def init_database():
    """Initialize database with sample data."""
    # Create database engine
    engine = create_engine(settings.DATABASE_URL, echo=False)
    SessionLocal = sessionmaker(bind=engine)

    # Drop and recreate all tables
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()

    try:
        # ── Users ────────────────────────────────────────────────────────────
        print("\nDemo credentials:")
        # Bank side
        bank_admin_user = User(
            username='bank_admin',
            email='bank.admin@rfppricing.com',
            hashed_password=get_password_hash(_demo_password('SEED_BANK_ADMIN_PASSWORD', 'bank_admin')),
            role=RoleEnum.BANK_ADMIN,
            is_active=True,
        )
        finance_user = User(
            username='finance',
            email='finance@rfppricing.com',
            hashed_password=get_password_hash(_demo_password('SEED_FINANCE_PASSWORD', 'finance')),
            role=RoleEnum.FINANCE,
            is_active=True,
        )
        # Vendor side
        admin_user = User(
            username='admin',
            email='admin@rfppricing.com',
            hashed_password=get_password_hash(_demo_password('SEED_ADMIN_PASSWORD', 'admin')),
            role=RoleEnum.ADMIN,
            is_active=True,
        )
        sales_user = User(
            username='sales',
            email='sales@rfppricing.com',
            hashed_password=get_password_hash(_demo_password('SEED_SALES_PASSWORD', 'sales')),
            role=RoleEnum.SALES,
            is_active=True,
        )
        db.add_all([bank_admin_user, finance_user, admin_user, sales_user])
        db.flush()

        print(f"\n✓ Created users: {bank_admin_user.username} (bank), {finance_user.username} (bank), {admin_user.username} (vendor), {sales_user.username} (vendor)")

        # ── Pricing categories ────────────────────────────────────────────────
        hardware_cat = PricingCategory(name='Hardware', level=0)
        servers_cat = PricingCategory(name='Servers', level=1, parent_id=1)
        storage_cat = PricingCategory(name='Storage', level=1, parent_id=1)
        software_cat = PricingCategory(name='Software', level=0)
        licenses_cat = PricingCategory(name='Licenses', level=1, parent_id=4)
        cloud_cat = PricingCategory(name='Cloud', level=0)
        aws_cat = PricingCategory(name='AWS', level=1, parent_id=6)
        gcp_cat = PricingCategory(name='GCP', level=1, parent_id=6)

        db.add_all([hardware_cat, servers_cat, storage_cat, software_cat, licenses_cat, cloud_cat, aws_cat, gcp_cat])
        db.flush()

        print(f"✓ Created pricing categories")

        # ── Pricing items ─────────────────────────────────────────────────────
        hardware_items = [
            PricingItem(
                category_id=2, name='Dell PowerEdge R750 Server', vendor='Dell',
                price=15000, currency='USD', region='SG', cost_type=CostTypeEnum.HARDWARE,
                unit='each', sku='HW-DL-750-SG'
            ),
            PricingItem(
                category_id=2, name='HPE ProLiant DL380', vendor='HPE',
                price=18000, currency='USD', region='SG', cost_type=CostTypeEnum.HARDWARE,
                unit='each', sku='HW-HPE-380-SG'
            ),
            PricingItem(
                category_id=3, name='NetApp AFF A300 Storage', vendor='NetApp',
                price=45000, currency='USD', region='SG', cost_type=CostTypeEnum.HARDWARE,
                unit='each', sku='HW-NT-A300-SG'
            ),
            PricingItem(
                category_id=5, name='Red Hat Enterprise Linux', vendor='Red Hat',
                price=1500, currency='USD', cost_type=CostTypeEnum.SOFTWARE,
                unit='year', sku='SW-RHEL-SUB'
            ),
            PricingItem(
                category_id=5, name='Oracle Database Enterprise', vendor='Oracle',
                price=25000, currency='USD', cost_type=CostTypeEnum.SOFTWARE,
                unit='year', sku='SW-ORA-DB'
            ),
            PricingItem(
                category_id=7, name='EC2 m5.2xlarge', vendor='AWS',
                price=0.352, currency='USD', region='SG', cost_type=CostTypeEnum.CLOUD,
                unit='hour', sku='CL-AWS-EC2-M5-2XL'
            ),
            PricingItem(
                category_id=7, name='EBS gp3 Storage', vendor='AWS',
                price=0.12, currency='USD', region='SG', cost_type=CostTypeEnum.CLOUD,
                unit='GB-month', sku='CL-AWS-EBS-GP3'
            ),
            PricingItem(
                category_id=7, name='RDS PostgreSQL Multi-AZ', vendor='AWS',
                price=0.65, currency='USD', region='SG', cost_type=CostTypeEnum.CLOUD,
                unit='hour', sku='CL-AWS-RDS-PG'
            ),
            PricingItem(
                category_id=8, name='Compute Engine n2-standard-4', vendor='GCP',
                price=0.328, currency='USD', region='SG', cost_type=CostTypeEnum.CLOUD,
                unit='hour', sku='CL-GCP-CE-N2-4'
            ),
            PricingItem(
                category_id=8, name='Cloud SQL for PostgreSQL', vendor='GCP',
                price=0.58, currency='USD', region='SG', cost_type=CostTypeEnum.CLOUD,
                unit='hour', sku='CL-GCP-CS-PG'
            ),
        ]
        db.add_all(hardware_items)
        db.flush()

        print(f"✓ Created {len(hardware_items)} pricing items")

        # ── Margin rules ──────────────────────────────────────────────────────
        margin_rules = [
            MarginRule(
                rule_name='Hardware Standard Markup',
                description='Standard 20% markup on hardware items',
                priority=10,
                conditions={'category': 'hardware'},
                action={'markup_percentage': 20},
                is_active=True,
                active_from=datetime.now(UTC),
            ),
            MarginRule(
                rule_name='Software Premium',
                description='25% markup on software licenses',
                priority=10,
                conditions={'category': 'software'},
                action={'markup_percentage': 25},
                is_active=True,
                active_from=datetime.now(UTC),
            ),
            MarginRule(
                rule_name='Cloud Services',
                description='15% markup on cloud services',
                priority=10,
                conditions={'category': 'cloud'},
                action={'markup_percentage': 15},
                is_active=True,
                active_from=datetime.now(UTC),
            ),
            MarginRule(
                rule_name='Singapore Region Premium',
                description='5% additional markup for Singapore region',
                priority=5,
                conditions={'region': 'SG'},
                action={'markup_percentage': 5},
                is_active=True,
                active_from=datetime.now(UTC),
            ),
        ]
        db.add_all(margin_rules)
        db.flush()

        print(f"✓ Created {len(margin_rules)} margin rules")

        # ── Bank project (owned by bank_admin) ────────────────────────────────
        # This project has a fully approved baseline and published RFP so that
        # vendor users see invitations immediately after first login.
        bank_project = Project(
            name='Bank of Singapore - Core Banking Platform',
            customer_name='Bank of Singapore',
            region='Singapore',
            opportunity_type='RFP',
            rfp_pricing_model='managed_service',
            card_volume_forecast_5y=5000000,
            card_volume_forecast_10y=12000000,
            transaction_volume_forecast_5y=50000000,
            transaction_volume_forecast_10y=120000000,
            status=ProjectStatusEnum.UNDER_REVIEW,
            owner_id=bank_admin_user.id,
            side='bank',
            project_code='PRJ-BOS-2026-001',
            rfp_status='published',
            rfp_deadline=datetime.now(UTC) + timedelta(days=30),
            rfp_budget_visibility='hidden',
            published_to_suppliers=True,
        )
        db.add(bank_project)
        db.flush()

        print(f"✓ Created bank project: {bank_project.name} (id={bank_project.id})")

        # ── Approved baseline for the bank project ────────────────────────────
        # Required by publish_rfp state machine gate. Both approval stages done.
        baseline = ProjectBaseline(
            project_id=bank_project.id,
            version=1,
            baseline_name='Initial Cost Estimate v1',
            description='AI-assisted baseline for Core Banking Platform RFP',
            estimated_total_cost=1250000,
            estimated_customization_cost=250000,
            estimated_effort_hours=4800,
            estimated_duration_weeks=24,
            confidence_level='high',
            estimation_method='ai_predicted',
            breakdown={
                'hardware': 450000,
                'software': 300000,
                'cloud': 200000,
                'man_day': 300000,
            },
            # Two-stage approval: both stages approved
            approval_stage='approved',
            approval_status='approved',
            technical_approver_id=bank_admin_user.id,
            technical_approval_date=datetime.now(UTC) - timedelta(days=5),
            technical_comments='Technical review passed. Architecture is sound.',
            executive_approver_id=bank_admin_user.id,
            executive_approval_date=datetime.now(UTC) - timedelta(days=2),
            executive_comments='Executive approval granted. Proceed to publish.',
            created_by=bank_admin_user.id,
        )
        db.add(baseline)
        db.flush()

        print(f"✓ Created approved baseline for project {bank_project.id}")

        # ── RFP Draft (the published document vendors will read) ───────────────
        rfp_draft = RfpDraft(
            project_id=bank_project.id,
            user_id=bank_admin_user.id,
            title='Bank of Singapore - Core Banking Platform RFP',
            cover_letter=(
                'Dear Vendor,\n\n'
                'Bank of Singapore invites you to submit a proposal for the Core Banking Platform '
                'modernisation project. We are seeking a comprehensive managed service solution '
                'covering hardware, software, cloud infrastructure, and professional services.\n\n'
                'Please review the requirements and submit your best proposal by the deadline.'
            ),
            requirements_summary=(
                'We require a modern, scalable core banking platform supporting:\n'
                '• 5M+ card accounts and 50M+ annual transactions (5-year horizon)\n'
                '• 24/7 high-availability with 99.99% uptime SLA\n'
                '• Full regulatory compliance (MAS TRM, PCI-DSS)\n'
                '• Real-time transaction processing with sub-200ms response times\n'
                '• Seamless integration with existing payment rails (FAST, GIRO, PayNow)'
            ),
            scope_of_work=(
                '1. Core banking engine deployment and configuration\n'
                '2. Infrastructure provisioning (on-premise + hybrid cloud)\n'
                '3. Data migration from legacy systems\n'
                '4. Integration with payment networks\n'
                '5. Staff training and knowledge transfer\n'
                '6. 3-year managed service and support'
            ),
            technical_requirements=(
                '• Active-active data centre setup across two Singapore sites\n'
                '• Kubernetes-based container orchestration\n'
                '• HSM for cryptographic key management\n'
                '• End-to-end encryption for all data in transit and at rest\n'
                '• Automated disaster recovery with RPO < 1 hour, RTO < 4 hours'
            ),
            compliance_requirements=(
                '• MAS Technology Risk Management (TRM) Guidelines compliance\n'
                '• PCI-DSS Level 1 certification\n'
                '• ISO 27001 certification required\n'
                '• Vendor must be a MAS-regulated or MAS-approved service provider'
            ),
            pricing_requirements=(
                'Please provide pricing in USD broken down by:\n'
                '• One-time capital expenditure (hardware, licences, implementation)\n'
                '• Monthly recurring charges (MRC) for managed service\n'
                '• Professional services / man-day rates\n'
                'Pricing should cover a 5-year contract term with optional 5-year extension.'
            ),
            evaluation_criteria=(
                '1. Technical capability and solution fit (30%)\n'
                '2. Price competitiveness (25%)\n'
                '3. Implementation methodology and timeline (20%)\n'
                '4. Vendor experience with similar deployments (15%)\n'
                '5. Support and SLA commitments (10%)'
            ),
            timeline=(
                '• RFP submission deadline: +30 days from issue date\n'
                '• Vendor presentations: +45 days\n'
                '• Best and Final Offer (BAFO): +60 days\n'
                '• Vendor selection: +75 days\n'
                '• Contract signing: +90 days\n'
                '• Project kick-off: +120 days'
            ),
            terms_and_conditions=(
                '• Proposals must remain valid for 90 days after submission\n'
                '• Bank of Singapore reserves the right to accept or reject any proposal\n'
                '• All information shared under this RFP is confidential\n'
                '• Vendors must disclose any conflicts of interest'
            ),
            status='published',
        )
        db.add(rfp_draft)
        db.flush()

        print(f"✓ Created RFP draft for project {bank_project.id}")

        # ── RFP Invitations for both vendor users ─────────────────────────────
        # Both admin (vendor super-user) and sales (standard vendor) receive invitations.
        invitation_admin = RfpInvitation(
            project_id=bank_project.id,
            supplier_id=admin_user.id,
            status='sent',
            sent_at=datetime.now(UTC) - timedelta(hours=2),
            message='You are invited to bid on the Core Banking Platform RFP.',
        )
        invitation_sales = RfpInvitation(
            project_id=bank_project.id,
            supplier_id=sales_user.id,
            status='sent',
            sent_at=datetime.now(UTC) - timedelta(hours=2),
            message='You are invited to bid on the Core Banking Platform RFP.',
        )
        db.add_all([invitation_admin, invitation_sales])
        db.flush()

        print(f"✓ Created RFP invitations for {admin_user.username} and {sales_user.username}")

        # ── Vendor project for admin user (already accepted) ──────────────────
        # Pre-create the vendor project copy so admin has a project to work with
        # immediately on first login (without needing to click "Accept" first).
        vendor_project_admin = Project(
            name=bank_project.name,
            customer_name=bank_project.customer_name,
            region=bank_project.region,
            opportunity_type=bank_project.opportunity_type,
            rfp_pricing_model=bank_project.rfp_pricing_model,
            card_volume_forecast_5y=bank_project.card_volume_forecast_5y,
            card_volume_forecast_10y=bank_project.card_volume_forecast_10y,
            transaction_volume_forecast_5y=bank_project.transaction_volume_forecast_5y,
            transaction_volume_forecast_10y=bank_project.transaction_volume_forecast_10y,
            status=ProjectStatusEnum.DRAFT,
            side='vendor',
            project_code='VND-BOS-2026-001',
            rfp_project_id=bank_project.id,
            vendor_user_id=admin_user.id,
            owner_id=admin_user.id,
        )
        db.add(vendor_project_admin)
        db.flush()

        # Mark admin invitation as accepted
        invitation_admin.status = 'accepted'
        invitation_admin.responded_at = datetime.now(UTC) - timedelta(hours=1)
        db.add(invitation_admin)

        print(f"✓ Created vendor project for {admin_user.username} (id={vendor_project_admin.id})")

        db.commit()
        print("\n✓ Database initialization complete!")
        print("\nSet these env vars to control seed passwords:")
        print("  SEED_BANK_ADMIN_PASSWORD, SEED_FINANCE_PASSWORD")
        print("  SEED_ADMIN_PASSWORD, SEED_SALES_PASSWORD")

    except Exception as e:
        db.rollback()
        print(f"\n✗ Error during initialization: {e}")
        raise
    finally:
        db.close()


if __name__ == '__main__':
    init_database()
