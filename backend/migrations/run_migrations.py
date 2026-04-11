"""
Migration runner for RFP Pricing Platform database migrations.

Usage:
    python migrations/run_migrations.py                    # Run all pending migrations
    python migrations/run_migrations.py --status           # Show migration status
    python migrations/run_migrations.py --rollback         # Rollback last migration
"""
import sys
import os
from pathlib import Path
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import text
from app.core.database import engine, SessionLocal

# Migrations directory
MIGRATIONS_DIR = Path(__file__).parent


def get_migration_files():
    """Get all migration files sorted by name."""
    migrations = sorted(MIGRATIONS_DIR.glob("*.sql"))
    return [m for m in migrations if m.name != "run_migrations.py"]


def get_applied_migrations():
    """Get list of applied migrations from database."""
    db = SessionLocal()
    try:
        # Create migrations table if it doesn't exist
        db.execute(text("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                id SERIAL PRIMARY KEY,
                migration_file VARCHAR(255) NOT NULL UNIQUE,
                applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """))
        db.commit()

        # Get applied migrations
        result = db.execute(text("SELECT migration_file FROM schema_migrations ORDER BY applied_at"))
        return set(row[0] for row in result)
    finally:
        db.close()


def apply_migration(migration_file):
    """Apply a single migration file."""
    print(f"Applying: {migration_file.name}")

    with open(migration_file, 'r') as f:
        sql = f.read()

    db = SessionLocal()
    try:
        # Split by semicolon and execute each statement
        # (basic approach, works for our migrations)
        statements = [s.strip() for s in sql.split(';') if s.strip()]

        for statement in statements:
            if statement:
                db.execute(text(statement))

        # Record migration
        db.execute(text("""
            INSERT INTO schema_migrations (migration_file)
            VALUES (:migration_file)
        """), {"migration_file": migration_file.name})

        db.commit()
        print(f"  ✓ Applied successfully")
        return True
    except Exception as e:
        db.rollback()
        print(f"  ✗ Failed: {e}")
        return False
    finally:
        db.close()


def show_status():
    """Show migration status."""
    all_migrations = get_migration_files()
    applied = get_applied_migrations()

    print("\n" + "=" * 60)
    print("Migration Status")
    print("=" * 60)

    if not all_migrations:
        print("No migration files found.")
        return

    for migration in all_migrations:
        status = "✓ Applied" if migration.name in applied else "○ Pending"
        print(f"  {status}  {migration.name}")

    print()
    print(f"Total: {len(all_migrations)} migrations, {len(applied)} applied")
    print()


def run_migrations():
    """Run all pending migrations."""
    all_migrations = get_migration_files()
    applied = get_applied_migrations()
    pending = [m for m in all_migrations if m.name not in applied]

    if not pending:
        print("No pending migrations.")
        return

    print(f"Found {len(pending)} pending migration(s)")
    print()

    for migration in pending:
        success = apply_migration(migration)
        if not success:
            print(f"\nMigration failed at {migration.name}")
            print("Please fix the issue and run again.")
            sys.exit(1)

    print()
    print("=" * 60)
    print("All migrations applied successfully!")
    print("=" * 60)


def rollback_last_migration():
    """Rollback the last applied migration."""
    applied = get_applied_migrations()

    if not applied:
        print("No migrations to rollback.")
        return

    # Get the last applied migration
    last_migration = sorted(applied)[-1]

    print(f"Rolling back: {last_migration}")
    print("⚠ WARNING: Automatic rollback is not supported.")
    print("You must manually revert the changes and then delete the migration record:")
    print(f"  DELETE FROM schema_migrations WHERE migration_file = '{last_migration}';")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description="Database migration runner")
    parser.add_argument("--status", action="store_true", help="Show migration status")
    parser.add_argument("--rollback", action="store_true", help="Rollback last migration")
    args = parser.parse_args()

    if args.status:
        show_status()
    elif args.rollback:
        rollback_last_migration()
    else:
        run_migrations()


if __name__ == "__main__":
    main()
