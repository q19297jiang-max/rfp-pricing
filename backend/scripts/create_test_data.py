"""Create test data for the RFP Pricing Platform.

This script creates:
- Bank users (bank_user, bank_executive)
- Test projects
- Vendor proposal assessments
- Project benchmarks
- Historical data
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timedelta
from sqlalchemy.orm import Session
from app.core.database import SessionLocal, init_db
from app.models import (
    User, RoleEnum, Project, ProjectBaseline, Quotation, QuotationLineItem,
    VendorProposalAssessment, ProjectBenchmark, CustomizationPricingRule,
    ProjectStatusEnum, CostTypeEnum, EstimationMethodEnum
)
from app.core.security import get_password_hash


def create_bank_users(db: Session):
    """Create bank user accounts."""
    users = []

    # Bank User
    bank_user = db.query(User).filter(User.username == "bank_user").first()
    if not bank_user:
        bank_user = User(
            username="bank_user",
            email="bank.user@example.com",
            hashed_password=get_password_hash("Admin123"),
            role=RoleEnum.BANK_USER,
            is_active=True,
        )
        db.add(bank_user)
        db.commit()
        db.refresh(bank_user)
    users.append(bank_user)

    # Bank Executive
    bank_exec = db.query(User).filter(User.username == "bank_exec").first()
    if not bank_exec:
        bank_exec = User(
            username="bank_exec",
            email="bank.exec@example.com",
            hashed_password=get_password_hash("Admin123"),
            role=RoleEnum.BANK_EXECUTIVE,
            is_active=True,
        )
        db.add(bank_exec)
        db.commit()
        db.refresh(bank_exec)
    users.append(bank_exec)

    # Sales user (supplier side)
    sales_user = db.query(User).filter(User.username == "sales_user").first()
    if not sales_user:
        sales_user = User(
            username="sales_user",
            email="sales@example.com",
            hashed_password=get_password_hash("Admin123"),
            role=RoleEnum.SALES,
            is_active=True,
        )
        db.add(sales_user)
        db.commit()
        db.refresh(sales_user)
    users.append(sales_user)

    print(f"✓ Created {len(users)} users:")
    print(f"  - bank_user / Admin123 (Bank User)")
    print(f"  - bank_exec / Admin123 (Bank Executive)")
    print(f"  - sales_user / Admin123 (Sales User)")

    return bank_user, bank_exec, sales_user


def create_projects(db: Session, bank_user: User, sales_user: User):
    """Create test projects."""
    projects = []

    # Project 1: Credit Card Launch (Bank-owned)
    project1 = Project(
        name="Credit Card Launch 2024",
        customer_name="Global Bank Corp",
        region="North America",
        opportunity_type="new_business",
        rfp_pricing_model="managed_service",
        card_volume_forecast_5y=1000000,
        transaction_volume_forecast_5y=50000000,
        status=ProjectStatusEnum.DRAFT,
        owner_id=bank_user.id,
        organization_type="bank",
        published_to_suppliers=False,
        target_budget=1500000,
        risk_tolerance="medium",
    )
    projects.append(project1)

    # Project 2: Digital Wallet (Bank-owned)
    project2 = Project(
        name="Digital Wallet Expansion",
        customer_name="TechBank Inc",
        region="Europe",
        opportunity_type="expansion",
        rfp_pricing_model="managed_service",
        card_volume_forecast_5y=500000,
        transaction_volume_forecast_5y=25000000,
        status=ProjectStatusEnum.UNDER_REVIEW,
        owner_id=bank_user.id,
        organization_type="bank",
        published_to_suppliers=True,
        rfp_deadline=datetime.now() + timedelta(days=30),
        target_budget=800000,
        risk_tolerance="low",
    )
    projects.append(project2)

    # Project 3: Payment Gateway (Supplier-owned)
    project3 = Project(
        name="Payment Gateway Integration",
        customer_name="RetailCo",
        region="Asia Pacific",
        opportunity_type="new_business",
        rfp_pricing_model="transactional",
        status=ProjectStatusEnum.SUBMITTED,
        owner_id=sales_user.id,
        organization_type="supplier",
    )
    projects.append(project3)

    for project in projects:
        db.add(project)
    db.commit()

    for project in projects:
        db.refresh(project)

    print(f"✓ Created {len(projects)} projects:")
    for p in projects:
        print(f"  - {p.name} ({p.organization_type})")

    return projects


def create_baselines(db: Session, projects: list, bank_user: User):
    """Create cost baselines for bank projects."""
    baselines = []

    # Baseline for Credit Card Launch
    baseline1 = ProjectBaseline(
        project_id=projects[0].id,
        version=1,
        estimated_total_cost=1150000,
        estimated_customization_cost=150000,
        estimated_effort_hours=7667,
        estimated_duration_weeks=48,
        confidence_level="high",
        estimation_method=EstimationMethodEnum.AI_PREDICTED,
        breakdown={
            "hardware": 287500,
            "software": 402500,
            "customization": 150000,
            "implementation": 287500,
            "other": 22500
        },
        comparable_project_ids=[],
        created_by=bank_user.id,
    )
    baselines.append(baseline1)

    # Baseline for Digital Wallet
    baseline2 = ProjectBaseline(
        project_id=projects[1].id,
        version=1,
        estimated_total_cost=850000,
        estimated_customization_cost=100000,
        estimated_effort_hours=5667,
        estimated_duration_weeks=36,
        confidence_level="medium",
        estimation_method=EstimationMethodEnum.AI_PREDICTED,
        breakdown={
            "hardware": 212500,
            "software": 297500,
            "customization": 100000,
            "implementation": 212500,
            "other": 27500
        },
        comparable_project_ids=[],
        created_by=bank_user.id,
    )
    baselines.append(baseline2)

    for baseline in baselines:
        db.add(baseline)
    db.commit()

    for baseline in baselines:
        db.refresh(baseline)

    print(f"✓ Created {len(baselines)} cost baselines")

    return baselines


def create_quotations(db: Session, projects: list, sales_user: User):
    """Create supplier quotations."""
    quotations = []

    # Quotation for Credit Card Launch
    quot1 = Quotation(
        project_id=projects[0].id,
        version_number=1,
        otc_factor=1.0,
        mrc_factor=0.1,
        subtotal=1250000,
        total_price=1250000,
        currency="USD",
        status="approved",
        created_by=sales_user.id,
        assessment_status="pending",
    )
    quotations.append(quot1)

    # Quotation for Digital Wallet
    quot2 = Quotation(
        project_id=projects[1].id,
        version_number=1,
        otc_factor=1.0,
        mrc_factor=0.1,
        subtotal=900000,
        total_price=900000,
        currency="USD",
        status="sent",
        created_by=sales_user.id,
        assessment_status="pending",
    )
    quotations.append(quot2)

    for quot in quotations:
        db.add(quot)
    db.commit()

    for quot in quotations:
        db.refresh(quot)

    print(f"✓ Created {len(quotations)} quotations")

    return quotations


def create_assessments(db: Session, quotations: list, projects: list, bank_user: User):
    """Create vendor proposal assessments."""
    assessments = []

    # Assessment for Credit Card Launch quotation
    assessment1 = VendorProposalAssessment(
        project_id=projects[0].id,
        quotation_id=quotations[0].id,
        technical_score=85,
        commercial_score=78,
        overall_score=82,
        total_price_vs_baseline="above",
        variance_percentage=8.7,
        variance_amount=100000,
        risk_level="low",
        risk_factors=[
            {"type": "timeline", "severity": "low", "description": "Slightly longer implementation timeline"},
        ],
        price_anomalies=[],
        missing_items=[],
        recommendation="recommended",
        notes="Competitive pricing with strong technical proposal",
        assessed_by=bank_user.id,
    )
    assessments.append(assessment1)

    # Assessment for Digital Wallet quotation
    assessment2 = VendorProposalAssessment(
        project_id=projects[1].id,
        quotation_id=quotations[1].id,
        technical_score=75,
        commercial_score=82,
        overall_score=79,
        total_price_vs_baseline="above",
        variance_percentage=5.9,
        variance_amount=50000,
        risk_level="medium",
        risk_factors=[
            {"type": "technical", "severity": "medium", "description": "Limited experience with digital wallet implementations"},
        ],
        price_anomalies=[],
        missing_items=["mobile_wallet_support"],
        recommendation="conditional",
        notes="Good commercial terms but requires technical clarification",
        assessed_by=bank_user.id,
    )
    assessments.append(assessment2)

    for assessment in assessments:
        db.add(assessment)
    db.commit()

    for assessment in assessments:
        db.refresh(assessment)

    # Link assessments to quotations
    quotations[0].vendor_assessment_id = assessments[0].id
    quotations[0].rank_position = 1
    quotations[1].vendor_assessment_id = assessments[1].id
    quotations[1].rank_position = 1
    db.commit()

    print(f"✓ Created {len(assessments)} vendor assessments")

    return assessments


def create_benchmarks(db: Session, bank_user: User):
    """Create historical project benchmarks."""
    benchmarks = []

    benchmark_data = [
        {
            "project_type": "credit_card",
            "project_category": "new_launch",
            "volume_scale": "large",
            "cost_range": "$800K-$1.1M",
            "cost_per_unit": 0.95,
            "customization_pct": 15.0,
            "duration_weeks": 44,
            "on_time_delivery": True,
            "outcome": "successful",
            "lessons_learned": "Early vendor selection reduced timeline by 15%. Custom loyalty program integration was key differentiator.",
            "feature_tags": ["contactless", "mobile_app", "loyalty"],
            "tech_stack_tags": ["Java", "PostgreSQL", "Kubernetes"],
        },
        {
            "project_type": "digital_wallet",
            "project_category": "new_platform",
            "volume_scale": "medium",
            "cost_range": "$600K-$700K",
            "cost_per_unit": 1.30,
            "customization_pct": 10.0,
            "duration_weeks": 32,
            "on_time_delivery": True,
            "outcome": "successful",
            "lessons_learned": "Cloud-native architecture reduced infrastructure costs. API-first design enabled faster integrations.",
            "feature_tags": ["p2p_payments", "qr_codes", "biometric_auth"],
            "tech_stack_tags": ["React", "Node.js", "AWS", "MongoDB"],
        },
        {
            "project_type": "payment_gateway",
            "project_category": "integration",
            "volume_scale": "medium",
            "cost_range": "$400K-$500K",
            "cost_per_unit": 0.45,
            "customization_pct": 20.0,
            "duration_weeks": 24,
            "on_time_delivery": False,
            "outcome": "challenged",
            "lessons_learned": "Underestimated PCI-DSS compliance effort. Additional testing required for security certification.",
            "feature_tags": ["pci_compliance", "tokenization", "fraud_detection"],
            "tech_stack_tags": [".NET", "SQL Server", "Azure"],
        },
        {
            "project_type": "mobile_banking",
            "project_category": "enhancement",
            "volume_scale": "medium",
            "cost_range": "$550K-$600K",
            "cost_per_unit": 1.16,
            "customization_pct": 5.0,
            "duration_weeks": 36,
            "on_time_delivery": True,
            "outcome": "successful",
            "lessons_learned": "Cross-platform development accelerated delivery. User testing revealed critical UX improvements.",
            "feature_tags": ["account_management", "bill_pay", "check_deposit"],
            "tech_stack_tags": ["React Native", "Firebase", "Node.js"],
        },
        {
            "project_type": "core_banking",
            "project_category": "migration",
            "volume_scale": "enterprise",
            "cost_range": "$2.2M-$2.8M",
            "cost_per_unit": 2.50,
            "customization_pct": 40.0,
            "duration_weeks": 96,
            "on_time_delivery": False,
            "outcome": "challenged",
            "lessons_learned": "Data migration complexity was underestimated. Parallel run period extended due to edge cases. Legacy system integration required significant rework.",
            "feature_tags": ["account_processing", "ledgers", "reporting"],
            "tech_stack_tags": ["COBOL", "Java", "Oracle", "Tibco"],
        },
        {
            "project_type": "card_processing",
            "project_category": "new_platform",
            "volume_scale": "large",
            "cost_range": "$350K-$400K",
            "cost_per_unit": 0.38,
            "customization_pct": 12.0,
            "duration_weeks": 20,
            "on_time_delivery": True,
            "outcome": "successful",
            "lessons_learned": "High-volume processing required significant optimization. Real-time fraud detection was critical requirement.",
            "feature_tags": ["authorization", "settlement", "fraud_detection"],
            "tech_stack_tags": ["Go", "Redis", "PostgreSQL", "Kafka"],
        },
    ]

    for data in benchmark_data:
        benchmark = ProjectBenchmark(**data)
        benchmarks.append(benchmark)
        db.add(benchmark)

    db.commit()

    print(f"✓ Created {len(benchmarks)} historical benchmarks")

    return benchmarks


def create_customization_rules(db: Session):
    """Create customization pricing rules."""
    rules = []

    rule_data = [
        {
            "rule_name": "Loyalty Program Integration",
            "category": "loyalty_program",
            "base_price": 50000,
            "unit": "fixed",
            "complexity_multiplier": 1.3,
            "effort_hours_base": 320,
            "description": "Points accrual, redemption, and tier management",
        },
        {
            "rule_name": "Contactless Payments",
            "category": "contactless",
            "base_price": 25000,
            "unit": "fixed",
            "complexity_multiplier": 1.0,
            "effort_hours_base": 160,
            "description": "NFC-enabled tap to pay functionality",
        },
        {
            "rule_name": "Mobile App Development",
            "category": "mobile_app",
            "base_price": 150000,
            "unit": "fixed",
            "complexity_multiplier": 1.7,
            "effort_hours_base": 1000,
            "description": "Native iOS and Android applications",
        },
        {
            "rule_name": "Digital Onboarding",
            "category": "digital_onboarding",
            "base_price": 75000,
            "unit": "fixed",
            "complexity_multiplier": 1.7,
            "effort_hours_base": 500,
            "description": "KYC verification and e-signature support",
        },
        {
            "rule_name": "AI-Powered Fraud Detection",
            "category": "ai_fraud",
            "base_price": 100000,
            "unit": "fixed",
            "complexity_multiplier": 1.7,
            "effort_hours_base": 650,
            "description": "Machine learning based transaction monitoring",
        },
        {
            "rule_name": "Co-Branding",
            "category": "co_brand",
            "base_price": 40000,
            "unit": "fixed",
            "complexity_multiplier": 1.3,
            "effort_hours_base": 250,
            "description": "Multiple brand card variants and management",
        },
        {
            "rule_name": "Instalment Plans",
            "category": "installments",
            "base_price": 60000,
            "unit": "fixed",
            "complexity_multiplier": 1.3,
            "effort_hours_base": 400,
            "description": "Buy now pay later functionality",
        },
        {
            "rule_name": "Virtual Cards",
            "category": "virtual_cards",
            "base_price": 55000,
            "unit": "fixed",
            "complexity_multiplier": 1.3,
            "effort_hours_base": 350,
            "description": "Temporary card numbers for online shopping",
        },
    ]

    for data in rule_data:
        rule = CustomizationPricingRule(**data)
        rules.append(rule)
        db.add(rule)

    db.commit()

    print(f"✓ Created {len(rules)} customization pricing rules")

    return rules


def main():
    """Create all test data."""
    print("=" * 60)
    print("Creating test data for RFP Pricing Platform")
    print("=" * 60)

    # Initialize database tables first
    print("Initializing database...")
    init_db()
    print("Database initialized.")

    db = SessionLocal()

    try:
        # Create users
        bank_user, bank_exec, sales_user = create_bank_users(db)

        # Create projects
        projects = create_projects(db, bank_user, sales_user)

        # Create baselines for bank projects
        baselines = create_baselines(db, projects, bank_user)

        # Create quotations
        quotations = create_quotations(db, projects, sales_user)

        # Create assessments
        assessments = create_assessments(db, quotations, projects, bank_user)

        # Create benchmarks
        benchmarks = create_benchmarks(db, bank_user)

        # Create customization rules
        rules = create_customization_rules(db)

        print("=" * 60)
        print("✅ Test data creation complete!")
        print("=" * 60)
        print("\n📝 Test Credentials:")
        print("  Bank User:     bank_user / Admin123")
        print("  Bank Exec:     bank_exec / Admin123")
        print("  Sales User:    sales_user / Admin123")
        print("\n🌐 Application URLs:")
        print("  Frontend:      http://localhost:5173")
        print("  Backend API:   http://localhost:8001")
        print("  API Docs:      http://localhost:8001/docs")
        print("\n" + "=" * 60)

    except Exception as e:
        print(f"❌ Error creating test data: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    main()
