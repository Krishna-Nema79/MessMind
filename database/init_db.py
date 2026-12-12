"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: database/init_db.py
Description: Standalone CLI database initialization script for SQLite/MySQL.
Ensures non-destructive table creation and optional 35-student sample seeding.
=============================================================================
"""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from sqlalchemy import text
from app import create_app
from app.config import Config
from app.extensions import db
from app.models.mess_record import MessRecord, SurplusAdvisory, SystemSetting
from database.seed_data import seed_database, generate_35_student_dataset


def init_database(seed: bool = False, reset: bool = False):
    print("=" * 65)
    print("🛠️ MESSMIND DATABASE INITIALIZATION UTILITY")
    print("=" * 65)

    info = Config.get_db_info()
    print(f"Target Database Type : {info['active_type'].upper()}")
    print(f"Connection Target    : {info['uri_masked']}")
    print("-" * 65)

    app = create_app()
    with app.app_context():
        try:
            with db.engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            print("✅ Connection check passed!")

            db.create_all()
            print("✅ Schema verification: All tables (mess_records, surplus_advisories, system_settings) exist.")

            record_count = MessRecord.query.count()
            advisory_count = SurplusAdvisory.query.count()

            print("📊 Current Database Counts:")
            print(f"   • Mess Daily Records : {record_count}")
            print(f"   • Surplus Advisories : {advisory_count}")

            if reset:
                print("\n♻️ Regenerating 35-student CSV and resetting sample database...")
                generate_35_student_dataset()
                seed_database(limit_records=240, force_reset=True)
            elif seed or record_count == 0:
                print("\n🌱 Seeding 35-student weight-based (kg) sample records...")
                seed_database(limit_records=240)

            print("-" * 65)
            print("🎉 Database is ready for operations!")
            print("=" * 65)

        except Exception as e:
            print(f"❌ Database initialization failed: {e}")
            sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Initialize MessMind Weight-Based Database.")
    parser.add_argument("--seed", action="store_true", help="Populate empty database with 35-student sample records")
    parser.add_argument("--reset", action="store_true", help="Regenerate sample dataset and reset seeded database")
    args = parser.parse_args()
    init_database(seed=args.seed, reset=args.reset)
