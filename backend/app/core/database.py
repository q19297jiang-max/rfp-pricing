"""Database connection and session management."""
from decimal import Decimal
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from .config import settings

# Create database engine
engine_args = {"echo": settings.DEBUG}
engine = create_engine(settings.DATABASE_URL, **engine_args)

# Create session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base()


def get_db():
    """Get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Initialize database tables."""
    Base.metadata.create_all(bind=engine)
    _apply_sqlite_compat_migrations()
    _ensure_default_admin_credentials()
    _ensure_default_catalog_baseline()


def _ensure_default_admin_credentials() -> None:
    """Ensure the default admin account always exists with the expected password."""
    from ..core.security import get_password_hash
    from ..models import RoleEnum, User

    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.username == "admin").first()
        hashed_password = get_password_hash("Admin123")

        if admin_user:
            admin_user.hashed_password = hashed_password
            admin_user.role = RoleEnum.ADMIN
            admin_user.is_active = True
            if not admin_user.email:
                admin_user.email = "admin@rfppricing.com"
        else:
            admin_user = User(
                username="admin",
                email="admin@rfppricing.com",
                hashed_password=hashed_password,
                role=RoleEnum.ADMIN,
                is_active=True,
            )
            db.add(admin_user)

        db.commit()
    finally:
        db.close()


def _normalize_catalog_name(raw: str) -> str:
    return str(raw or "").strip().lower().replace("-", " ").replace("_", " ")


def _ensure_default_catalog_baseline() -> None:
    """Ensure baseline level-0 categories and a default active man_day SKU exist."""
    from ..models import CostTypeEnum, PricingCategory, PricingItem

    db = SessionLocal()
    try:
        required_level0_names = ("Hardware", "Software", "Cloud", "Man Day")
        level0_categories = (
            db.query(PricingCategory)
            .filter(PricingCategory.level == 0)
            .all()
        )
        level0_by_key = {
            _normalize_catalog_name(category.name): category
            for category in level0_categories
        }

        for name in required_level0_names:
            normalized = _normalize_catalog_name(name)
            if normalized in level0_by_key:
                continue
            category = PricingCategory(name=name, level=0)
            db.add(category)
            db.flush()
            level0_by_key[normalized] = category

        man_day_root = level0_by_key[_normalize_catalog_name("Man Day")]
        man_day_leaf = (
            db.query(PricingCategory)
            .filter(PricingCategory.parent_id == man_day_root.id)
            .order_by(PricingCategory.id.asc())
            .first()
        )
        if man_day_leaf is None:
            man_day_leaf = PricingCategory(
                name="Professional Services",
                level=1,
                parent_id=man_day_root.id,
            )
            db.add(man_day_leaf)
            db.flush()

        active_man_day_item = (
            db.query(PricingItem.id)
            .filter(
                PricingItem.is_active.is_(True),
                PricingItem.cost_type == CostTypeEnum.MAN_DAY,
            )
            .first()
        )

        if not active_man_day_item:
            default_sku = "MD-DEFAULT-SVC-DAY"
            default_item = db.query(PricingItem).filter(PricingItem.sku == default_sku).first()

            if default_item is None:
                db.add(
                    PricingItem(
                        category_id=man_day_leaf.id,
                        sku=default_sku,
                        name="Default Professional Services Man Day",
                        description="Auto-provisioned fallback SKU for man-day pricing coverage.",
                        vendor="Internal",
                        price=Decimal("800.00"),
                        currency="USD",
                        cost_type=CostTypeEnum.MAN_DAY,
                        unit="day",
                        is_active=True,
                    )
                )
            else:
                default_item.category_id = man_day_leaf.id
                default_item.cost_type = CostTypeEnum.MAN_DAY
                default_item.unit = default_item.unit or "day"
                default_item.currency = default_item.currency or "USD"
                default_item.price = default_item.price or Decimal("800.00")
                default_item.is_active = True

        db.commit()
    finally:
        db.close()


def _apply_sqlite_compat_migrations() -> None:
    """Apply lightweight compatibility migrations for SQLite dev databases.

    This project currently uses SQLAlchemy models directly without Alembic
    migrations. For existing local SQLite files, ``create_all`` won't add new
    columns to existing tables. This patch adds known missing columns safely.
    """
    if engine.url.get_backend_name() != "sqlite":
        return

    required_document_columns = {
        "parsed_at": "DATETIME",
        "parse_error": "TEXT",
        "extracted_data": "JSON",
    }
    required_quotation_columns = {
        "gross_margin": "NUMERIC(14,2)",
        "margin_percentage": "NUMERIC(5,2) DEFAULT 0",
        "price_before_discount": "NUMERIC(14,2) DEFAULT 0",
        "otc_amount": "NUMERIC(14,2) DEFAULT 0",
        "mrc_amount": "NUMERIC(14,2) DEFAULT 0",
        "contract_duration_years": "INTEGER DEFAULT 5",
        "total_price": "NUMERIC(14,2) DEFAULT 0",
        "quotation_code": "VARCHAR(60)",
        "baseline_source": "VARCHAR(64) DEFAULT 'manual'",
        "baseline_sample_size": "INTEGER DEFAULT 0",
    }
    required_margin_rule_columns = {
        "rule_code": "VARCHAR(40)",
        "status": "VARCHAR(20) DEFAULT 'DRAFT'",
        "reviewed_by": "INTEGER",
        "reviewed_at": "DATETIME",
        "released_by": "INTEGER",
        "released_at": "DATETIME",
    }
    required_project_columns = {
        "project_code": "VARCHAR(40)",
        "rfp_pricing_model": "VARCHAR(32) DEFAULT 'managed_service'",
        "status": "VARCHAR(32) DEFAULT 'DRAFT'",
        "assigned_to": "INTEGER",
        "deadline": "DATETIME",
        "card_volume_forecast_5y": "NUMERIC(18,2) DEFAULT 0",
        "card_volume_forecast_10y": "NUMERIC(18,2) DEFAULT 0",
        "transaction_volume_forecast_5y": "NUMERIC(18,2) DEFAULT 0",
        "transaction_volume_forecast_10y": "NUMERIC(18,2) DEFAULT 0",
    }
    required_margin_application_columns = {
        "project_id": "INTEGER",
    }

    with engine.begin() as conn:
        table_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='documents'"
        ).fetchone()
        if not table_exists:
            return

        existing_columns = {
            row[1]
            for row in conn.exec_driver_sql("PRAGMA table_info(documents)").fetchall()
        }

        for column_name, column_type in required_document_columns.items():
            if column_name not in existing_columns:
                conn.exec_driver_sql(
                    f"ALTER TABLE documents ADD COLUMN {column_name} {column_type}"
                )

        quotation_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='quotations'"
        ).fetchone()
        if quotation_exists:
            quotation_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(quotations)").fetchall()
            }
            for column_name, column_type in required_quotation_columns.items():
                if column_name not in quotation_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE quotations ADD COLUMN {column_name} {column_type}"
                    )

        margin_rule_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='margin_rules'"
        ).fetchone()
        if margin_rule_exists:
            margin_rule_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(margin_rules)").fetchall()
            }
            for column_name, column_type in required_margin_rule_columns.items():
                if column_name not in margin_rule_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE margin_rules ADD COLUMN {column_name} {column_type}"
                    )

        project_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='projects'"
        ).fetchone()
        if project_exists:
            project_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(projects)").fetchall()
            }
            for column_name, column_type in required_project_columns.items():
                if column_name not in project_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE projects ADD COLUMN {column_name} {column_type}"
                    )

        margin_application_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='margin_rule_applications'"
        ).fetchone()
        if margin_application_exists:
            margin_application_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(margin_rule_applications)").fetchall()
            }
            for column_name, column_type in required_margin_application_columns.items():
                if column_name not in margin_application_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE margin_rule_applications ADD COLUMN {column_name} {column_type}"
                    )

        pricing_categories_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pricing_categories'"
        ).fetchone()
        if pricing_categories_exists:
            conn.exec_driver_sql(
                "UPDATE pricing_categories SET parent_id = NULL WHERE parent_id = id"
            )
            conn.exec_driver_sql(
                "UPDATE pricing_categories "
                "SET parent_id = NULL "
                "WHERE parent_id IS NOT NULL "
                "AND parent_id NOT IN (SELECT id FROM pricing_categories)"
            )
            # Break direct two-node cycles by promoting the higher id node to root.
            conn.exec_driver_sql(
                "UPDATE pricing_categories "
                "SET parent_id = NULL "
                "WHERE id IN ("
                "  SELECT c1.id "
                "  FROM pricing_categories c1 "
                "  JOIN pricing_categories c2 ON c1.parent_id = c2.id "
                "  WHERE c2.parent_id = c1.id AND c1.id > c2.id"
                ")"
            )
            conn.exec_driver_sql(
                "UPDATE pricing_categories SET level = 0 WHERE parent_id IS NULL"
            )
            conn.exec_driver_sql(
                "UPDATE pricing_categories "
                "SET level = ("
                "  SELECT COALESCE(parent.level, 0) + 1 "
                "  FROM pricing_categories parent "
                "  WHERE parent.id = pricing_categories.parent_id"
                ") "
                "WHERE parent_id IS NOT NULL"
            )

        conn.exec_driver_sql(
            "UPDATE projects SET project_code = printf('PRJ-%06d', id) WHERE project_code IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE margin_rules SET rule_code = printf('MR-%06d', id) WHERE rule_code IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE margin_rules SET status = CASE lower(status) "
            "WHEN 'draft' THEN 'DRAFT' "
            "WHEN 'in_review' THEN 'IN_REVIEW' "
            "WHEN 'released' THEN 'RELEASED' "
            "WHEN 'archived' THEN 'ARCHIVED' "
            "ELSE status END "
            "WHERE status IS NOT NULL"
        )
        conn.exec_driver_sql(
            "UPDATE quotations SET quotation_code = printf('Q-%06d-V%03d', project_id, version_number) WHERE quotation_code IS NULL"
        )

        # Only update margin_rule_applications if the table exists
        margin_applications_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='margin_rule_applications'"
        ).fetchone()
        if margin_applications_exists:
            conn.exec_driver_sql(
                "UPDATE margin_rule_applications "
                "SET project_id = (SELECT project_id FROM quotations WHERE quotations.id = margin_rule_applications.quotation_id) "
                "WHERE project_id IS NULL"
            )

        conn.exec_driver_sql(
            "UPDATE projects SET rfp_pricing_model = 'managed_service' WHERE rfp_pricing_model IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE quotations SET baseline_source = 'manual' WHERE baseline_source IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE quotations SET baseline_sample_size = 0 WHERE baseline_sample_size IS NULL"
        )
