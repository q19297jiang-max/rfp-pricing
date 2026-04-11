"""Initialize database with sample data."""
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import bcrypt
from datetime import UTC, datetime

# Add parent directory to path
sys.path.append('.')

from app.models import (
    Base, User, PricingCategory, PricingItem, MarginRule,
    Project, Document, Quotation, QuotationLineItem,
    ProjectStatusEnum, CostTypeEnum, RoleEnum,
)
from app.core.config import settings


def get_password_hash(password: str) -> str:
    """Hash a password using bcrypt directly."""
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')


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
        # Create users
        admin_user = User(
            username='admin',
            email='admin@rfppricing.com',
            hashed_password=get_password_hash('Admin123'),
            role=RoleEnum.ADMIN,
            is_active=True,
        )
        sales_user = User(
            username='sales',
            email='sales@rfppricing.com',
            hashed_password=get_password_hash('Admin123'),
            role=RoleEnum.SALES,
            is_active=True,
        )
        finance_user = User(
            username='finance',
            email='finance@rfppricing.com',
            hashed_password=get_password_hash('Admin123'),
            role=RoleEnum.FINANCE,
            is_active=True,
        )
        db.add_all([admin_user, sales_user, finance_user])
        db.flush()

        print(f"✓ Created users: {admin_user.username}, {sales_user.username}, {finance_user.username}")

        # Create pricing categories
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

        # Create pricing items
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

        # Create margin rules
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

        # Create sample project
        project = Project(
            name='Bank of Singapore - Core Banking Platform',
            customer_name='Bank of Singapore',
            region='Singapore',
            opportunity_type='RFP',
            status=ProjectStatusEnum.DRAFT,
            owner_id=admin_user.id,
        )
        db.add(project)
        db.flush()

        print(f"✓ Created sample project: {project.name}")

        # Create sample quotation
        quotation = Quotation(
            project_id=project.id,
            version_number=1,
            subtotal=66000,
            discount_percentage=0,
            total_price=66000,
            currency='USD',
            status='draft',
            created_by=admin_user.id,
        )
        db.add(quotation)
        db.flush()

        print(f"✓ Created sample quotation v{quotation.version_number}")

        # Create sample line items
        line_items = [
            QuotationLineItem(
                quotation_id=quotation.id,
                name='Dell PowerEdge R750 Server',
                description='2x Dell PowerEdge R750 with 256GB RAM',
                quantity=2,
                unit_price=18000,  # 15000 + 20% margin
                line_total=36000,
                category='Servers',
                cost_type=CostTypeEnum.HARDWARE,
                pricing_item_id=1,
            ),
            QuotationLineItem(
                quotation_id=quotation.id,
                name='NetApp AFF A300 Storage',
                description='20TB NetApp AFF A300 with 3-year support',
                quantity=1,
                unit_price=27000,  # 45000 * 0.6 discount
                line_total=27000,
                category='Storage',
                cost_type=CostTypeEnum.HARDWARE,
                pricing_item_id=3,
            ),
            QuotationLineItem(
                quotation_id=quotation.id,
                name='Red Hat Enterprise Linux',
                description='4x RHEL licenses for 3 years',
                quantity=4,
                unit_price=1875,  # 1500 + 25% margin
                line_total=7500,
                category='Licenses',
                cost_type=CostTypeEnum.SOFTWARE,
                pricing_item_id=4,
            ),
        ]
        db.add_all(line_items)

        print(f"✓ Created {len(line_items)} quotation line items")

        db.commit()
        print("\n✓ Database initialization complete!")
        print("\nDemo credentials:")
        print("  admin / Admin123")
        print("  sales / Admin123")
        print("  finance / Admin123")

    except Exception as e:
        db.rollback()
        print(f"\n✗ Error during initialization: {e}")
        raise
    finally:
        db.close()


if __name__ == '__main__':
    init_database()
