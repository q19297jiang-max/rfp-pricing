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
    """Ensure the default admin accounts exist on first boot.

    Passwords are read from env vars ADMIN_DEFAULT_PASSWORD and
    BANK_ADMIN_DEFAULT_PASSWORD.  If not set, a random password is generated
    and printed to stdout once — the operator must capture it and store it
    securely.  The password is NEVER hardcoded.
    """
    import os
    import secrets
    from ..core.security import get_password_hash
    from ..models import RoleEnum, User

    def _get_or_generate(env_var: str, username: str) -> str:
        pwd = os.environ.get(env_var, "")
        if not pwd:
            pwd = secrets.token_urlsafe(16)
            print(
                f"\n⚠️  {env_var} not set. Generated one-time password for '{username}': {pwd}"
                "\n   Set this env var to silence this message and persist the password.\n"
            )
        return pwd

    admin_password = _get_or_generate("ADMIN_DEFAULT_PASSWORD", "admin")
    bank_admin_password = _get_or_generate("BANK_ADMIN_DEFAULT_PASSWORD", "bank_admin")

    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.username == "admin").first()
        if admin_user:
            admin_user.hashed_password = get_password_hash(admin_password)
            admin_user.role = RoleEnum.ADMIN
            admin_user.is_active = True
            if not admin_user.email:
                admin_user.email = "admin@rfppricing.com"
        else:
            admin_user = User(
                username="admin",
                email="admin@rfppricing.com",
                hashed_password=get_password_hash(admin_password),
                role=RoleEnum.ADMIN,
                is_active=True,
            )
            db.add(admin_user)

        bank_admin_user = db.query(User).filter(User.username == "bank_admin").first()
        if bank_admin_user:
            bank_admin_user.hashed_password = get_password_hash(bank_admin_password)
            bank_admin_user.role = RoleEnum.BANK_ADMIN
            bank_admin_user.is_active = True
            if not bank_admin_user.email:
                bank_admin_user.email = "bank_admin@rfppricing.com"
        else:
            db.add(User(
                username="bank_admin",
                email="bank_admin@rfppricing.com",
                hashed_password=get_password_hash(bank_admin_password),
                role=RoleEnum.BANK_ADMIN,
                is_active=True,
            ))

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
        "otc_factor": "NUMERIC(10,4)",
        "mrc_factor": "NUMERIC(10,4)",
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
        # Archive / workflow columns
        "pre_archive_status": "TEXT",
        "organization_type": "TEXT",
        "published_to_suppliers": "INTEGER DEFAULT 0",
        "rfp_deadline": "DATETIME",
        "rfp_questions_deadline": "DATETIME",
        "rfp_decision_date": "DATETIME",
        "rfp_budget_visibility": "TEXT DEFAULT 'hidden'",
        "rfp_status": "TEXT DEFAULT 'draft'",
        "selected_vendor_id": "INTEGER",
        "vendor_selection_date": "DATETIME",
        "vendor_selection_justification": "TEXT",
        "current_baseline_id": "INTEGER",
        "required_customizations": "TEXT",
        "target_budget": "NUMERIC(18,2)",
        "risk_tolerance": "TEXT",
        "workflow_state": "TEXT DEFAULT 'pricing'",
        # Dual-portal columns
        "side": "TEXT DEFAULT 'bank'",
        "rfp_project_id": "INTEGER",
        "vendor_user_id": "INTEGER",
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
            "UPDATE projects SET side = 'bank' WHERE side IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE quotations SET baseline_source = 'manual' WHERE baseline_source IS NULL"
        )
        conn.exec_driver_sql(
            "UPDATE quotations SET baseline_sample_size = 0 WHERE baseline_sample_size IS NULL"
        )

        # Migrate quotation_line_items
        qli_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='quotation_line_items'"
        ).fetchone()
        if qli_exists:
            qli_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(quotation_line_items)").fetchall()
            }
            required_qli_columns = {
                "is_generated": "INTEGER DEFAULT 0",
                "source_tag": "TEXT",
                "cost_type": "TEXT",
            }
            for column_name, column_type in required_qli_columns.items():
                if column_name not in qli_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE quotation_line_items ADD COLUMN {column_name} {column_type}"
                    )

            # project_baselines — add columns introduced after initial schema creation
            baseline_columns = {
                row[1] for row in conn.exec_driver_sql(
                    "SELECT * FROM pragma_table_info('project_baselines')"
                ).fetchall()
            }
            required_baseline_columns = {
                "baseline_name": "VARCHAR(200)",
                "description": "TEXT",
                "estimation_data": "JSON",
                "ai_prediction": "JSON",
                "notes": "TEXT",
                "methodology": "VARCHAR(50)",
                "updated_at": "DATETIME",
            }
            for column_name, column_type in required_baseline_columns.items():
                if column_name not in baseline_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE project_baselines ADD COLUMN {column_name} {column_type}"
                    )

            # Normalize enum values stored as uppercase NAME to lowercase VALUE.
            # SQLAlchemy Enum(SomeEnum) columns on SQLite can end up storing the
            # Python enum member name ('AI_PREDICTED') instead of its value
            # ('ai_predicted'), which causes LookupError on read-back.
            conn.exec_driver_sql(
                "UPDATE project_baselines "
                "SET estimation_method = lower(estimation_method) "
                "WHERE estimation_method IS NOT NULL "
                "AND estimation_method != lower(estimation_method)"
            )
            conn.exec_driver_sql(
                "UPDATE project_baselines "
                "SET confidence_level = lower(confidence_level) "
                "WHERE confidence_level IS NOT NULL "
                "AND confidence_level != lower(confidence_level)"
            )

        # rfp_invitations — fix SERIAL PK (PostgreSQL type not recognised by SQLite)
        # and add columns introduced after initial schema creation.
        rfp_inv_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='rfp_invitations'"
        ).fetchone()
        if rfp_inv_exists:
            rfp_inv_id_type = conn.exec_driver_sql(
                "SELECT type FROM pragma_table_info('rfp_invitations') WHERE name='id'"
            ).fetchone()
            if rfp_inv_id_type and rfp_inv_id_type[0].upper() != "INTEGER":
                # The table was created with SERIAL (PostgreSQL type) which SQLite does
                # not recognise as AUTOINCREMENT — PK values are never generated.
                # Recreate the table with proper INTEGER PRIMARY KEY.
                # Safe because this table is empty in practice (invitations are
                # transient and created fresh each publish cycle).
                conn.exec_driver_sql("DROP TABLE IF EXISTS rfp_invitations")
                conn.exec_driver_sql(
                    "CREATE TABLE rfp_invitations ("
                    "  id INTEGER PRIMARY KEY AUTOINCREMENT,"
                    "  project_id INTEGER NOT NULL,"
                    "  supplier_id INTEGER NOT NULL,"
                    "  invitation_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
                    "  sent_at DATETIME,"
                    "  viewed_at DATETIME,"
                    "  viewed_date TIMESTAMP,"
                    "  responded_at DATETIME,"
                    "  status VARCHAR(20) DEFAULT 'pending',"
                    "  message TEXT,"
                    "  questions TEXT,"
                    "  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,"
                    "  updated_at TIMESTAMP"
                    ")"
                )
            else:
                rfp_inv_columns = {
                    row[1]
                    for row in conn.exec_driver_sql("PRAGMA table_info(rfp_invitations)").fetchall()
                }
                required_rfp_inv_columns = {
                    "sent_at": "DATETIME",
                    "viewed_at": "DATETIME",
                    "responded_at": "DATETIME",
                    "message": "TEXT",
                }
                for column_name, column_type in required_rfp_inv_columns.items():
                    if column_name not in rfp_inv_columns:
                        conn.exec_driver_sql(
                            f"ALTER TABLE rfp_invitations ADD COLUMN {column_name} {column_type}"
                        )

        # rfp_drafts — add rich-text section columns introduced after initial schema creation
        rfp_drafts_exists = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='rfp_drafts'"
        ).fetchone()
        if rfp_drafts_exists:
            rfp_drafts_columns = {
                row[1]
                for row in conn.exec_driver_sql("PRAGMA table_info(rfp_drafts)").fetchall()
            }
            required_rfp_drafts_columns = {
                "title": "VARCHAR(500)",
                "cover_letter": "TEXT",
                "requirements_summary": "TEXT",
                "scope_of_work": "TEXT",
                "technical_requirements": "TEXT",
                "compliance_requirements": "TEXT",
                "pricing_requirements": "TEXT",
                "evaluation_criteria": "TEXT",
                "timeline": "TEXT",
                "terms_and_conditions": "TEXT",
                "status": "VARCHAR(20) DEFAULT 'draft'",
                "user_id": "INTEGER",
            }
            for column_name, column_type in required_rfp_drafts_columns.items():
                if column_name not in rfp_drafts_columns:
                    conn.exec_driver_sql(
                        f"ALTER TABLE rfp_drafts ADD COLUMN {column_name} {column_type}"
                    )
