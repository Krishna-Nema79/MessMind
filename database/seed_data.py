"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: database/seed_data.py
Description: Generates and seeds a weight-based (kg) sample/synthetic dataset
representing a 35-student hostel mess across Breakfast, Lunch, Snacks, and Dinner.
NOTE: All generated records are SAMPLE / SYNTHETIC DATA for demonstration and
testing only—NOT real-world hostel survey results.
=============================================================================
"""

import csv
import random
import sys
from datetime import datetime, date, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app import create_app
from app.extensions import db
from app.models.mess_record import (
    MessRecord,
    SurplusAdvisory,
    SystemSetting,
    DEFAULT_RESIDENT_STUDENTS,
    SURPLUS_THRESHOLD_KG,
)

RAW_CSV_PATH = BASE_DIR / "data" / "raw" / "synthetic_mess_data.csv"
CLEANED_CSV_PATH = BASE_DIR / "data" / "processed" / "cleaned_mess_data.csv"

SESSION_CONFIG = {
    "Breakfast": {
        "menus": [
            ("Idli, Vada & Sambar", 0.90),
            ("Masala Dosa & Chutney", 0.82),
            ("Aloo Paratha & Curd", 0.85),
            ("Poha & Sprouts", 1.05),
            ("Upma & Coconut Chutney", 1.25),
            ("Poori & Aloo Sabzi", 0.95),
        ],
        "prep_range": (9.8, 13.4),
        "base_waste_pct": (16.5, 25.0),
        "curr_waste_pct": (8.5, 14.5),
    },
    "Lunch": {
        "menus": [
            ("Rajma Masala & Steamed Rice", 0.88),
            ("Dal Makhani, Roti & Rice", 0.92),
            ("Veg Biryani & Raita", 0.78),
            ("Chole Bhature & Jeera Rice", 0.95),
            ("Sambar, Rasam, Rice & Poriyal", 1.10),
            ("Kadhi Pakoda & Rice", 1.18),
        ],
        "prep_range": (15.2, 20.5),
        "base_waste_pct": (16.0, 24.5),
        "curr_waste_pct": (8.5, 14.0),
    },
    "Snacks": {
        "menus": [
            ("Samosa & Mint Chutney", 0.80),
            ("Bread Pakoda & Tea", 0.95),
            ("Masala Sweet Corn & Tea", 1.05),
            ("Veg Sandwich & Coffee", 0.90),
            ("Aloo Bonda & Chutney", 1.10),
            ("Bhel Puri & Lemon Tea", 1.15),
        ],
        "prep_range": (4.2, 7.0),
        "base_waste_pct": (14.5, 22.5),
        "curr_waste_pct": (7.0, 12.5),
    },
    "Dinner": {
        "menus": [
            ("Paneer Butter Masala & Chapati", 0.82),
            ("Dal Tadka, Jeera Rice & Roti", 0.95),
            ("Mixed Veg Curry & Phulka", 1.15),
            ("Veg Pulao & Dal Fry", 1.00),
            ("Aloo Gobi & Chapati", 1.12),
            ("Chana Masala & Roti/Rice", 0.98),
        ],
        "prep_range": (13.6, 18.4),
        "base_waste_pct": (17.5, 26.5),
        "curr_waste_pct": (9.5, 15.5),
    },
}


def generate_35_student_dataset(days: int = 60, end_date: date = date(2026, 11, 23), seed: int = 35):
    """
    Generates a deterministic sample/synthetic weight-based (kg) dataset for a
    hostel mess with 35 resident students across Breakfast, Lunch, Snacks, and Dinner.
    Baseline cutoff is 2026-11-01 so analytics shows before-vs-after reduction cleanly.
    """
    rng = random.Random(seed)
    start_date = end_date - timedelta(days=days - 1)
    cutoff_date = date(2026, 11, 1)
    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

    rows = []
    for day_idx in range(days):
        curr_date = start_date + timedelta(days=day_idx)
        day_name = day_names[curr_date.weekday()]
        is_weekend = curr_date.weekday() >= 5
        is_current_period = curr_date >= cutoff_date

        # Weekend factor slightly lowers hostel dining volume (some residents step out)
        weekend_scale = rng.uniform(0.86, 0.95) if is_weekend else rng.uniform(0.96, 1.04)

        for meal_type in ("Breakfast", "Lunch", "Snacks", "Dinner"):
            cfg = SESSION_CONFIG[meal_type]
            menu_name, dish_waste_factor = rng.choice(cfg["menus"])

            prep_min, prep_max = cfg["prep_range"]
            food_prepared_kg = round(rng.uniform(prep_min, prep_max) * weekend_scale, 2)

            pct_min, pct_max = cfg["curr_waste_pct"] if is_current_period else cfg["base_waste_pct"]
            # Wednesday slightly higher baseline variability to give distinct weekday analytics
            day_factor = 1.08 if day_name == "Wednesday" else (0.94 if day_name == "Sunday" else 1.0)
            target_waste_pct = rng.uniform(pct_min, pct_max) * dish_waste_factor * day_factor
            target_waste_pct = max(4.5, min(32.0, target_waste_pct))

            # Food Waste (kg) = Actual measured leftover food weight (kg)
            food_waste_kg = round(food_prepared_kg * (target_waste_pct / 100.0), 2)
            food_waste_kg = min(food_prepared_kg, max(0.15, food_waste_kg))

            # Food served (kg): realistic counter weight served (not directly used to compute waste_kg,
            # because plate waste + unserved kitchen food together form measured food_waste_kg)
            plate_waste_portion = round(food_waste_kg * rng.uniform(0.25, 0.55), 2)
            unserved_kitchen_kg = max(0.0, round(food_waste_kg - plate_waste_portion, 2))
            food_served_kg = round(max(0.0, min(food_prepared_kg, food_prepared_kg - unserved_kitchen_kg)), 2)

            waste_percentage = round((food_waste_kg / food_prepared_kg) * 100.0, 2)
            period_tag = "Tracking Active" if is_current_period else "Manual Baseline"
            note = (
                f"[Sample/Synthetic Data - 35 Hostel Residents | {period_tag}] "
                f"{'Weekend turnout variation.' if is_weekend else 'Regular hostel dining session.'}"
            )

            rows.append({
                "record_date": curr_date.strftime("%Y-%m-%d"),
                "day_of_week": day_name,
                "meal_type": meal_type,
                "menu_name": menu_name,
                "resident_students": DEFAULT_RESIDENT_STUDENTS,
                "food_prepared_kg": f"{food_prepared_kg:.2f}",
                "food_served_kg": f"{food_served_kg:.2f}",
                "food_waste_kg": f"{food_waste_kg:.2f}",
                "waste_percentage": f"{waste_percentage:.2f}",
                "data_type": "Sample/Synthetic Data",
                "notes": note,
            })

    fieldnames = [
        "record_date",
        "day_of_week",
        "meal_type",
        "menu_name",
        "resident_students",
        "food_prepared_kg",
        "food_served_kg",
        "food_waste_kg",
        "waste_percentage",
        "data_type",
        "notes",
    ]

    for csv_target in (RAW_CSV_PATH, CLEANED_CSV_PATH):
        csv_target.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_target, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    print(f"✅ Generated {len(rows)} sample/synthetic weight-based records for 35 hostel students.")
    return rows


def seed_database(limit_records: int = 240, force_reset: bool = False):
    """
    Seeds SQLite/MySQL database with the 35-student sample/synthetic kg dataset
    for Breakfast, Lunch, Snacks, and Dinner.
    """
    app = create_app()
    with app.app_context():
        if force_reset:
            SurplusAdvisory.query.delete()
            MessRecord.query.delete()
            db.session.commit()

        existing_count = MessRecord.query.count()
        if existing_count > 0 and not force_reset:
            print(f"ℹ️ Database already contains {existing_count} records. Seeding skipped.")
            return

        if not RAW_CSV_PATH.exists():
            generate_35_student_dataset()

        with open(RAW_CSV_PATH, mode="r", encoding="utf-8") as f:
            all_rows = list(csv.DictReader(f))

        selected_rows = all_rows[-limit_records:] if limit_records else all_rows
        records_to_insert = []

        for row in selected_rows:
            rec_date = datetime.strptime(row["record_date"], "%Y-%m-%d").date()
            rec = MessRecord(
                record_date=rec_date,
                day_of_week=row["day_of_week"],
                meal_type=row["meal_type"],
                menu_name=row["menu_name"],
                resident_students=int(row.get("resident_students", DEFAULT_RESIDENT_STUDENTS)),
                food_prepared_kg=float(row["food_prepared_kg"]),
                food_served_kg=float(row["food_served_kg"]) if row.get("food_served_kg") else None,
                food_waste_kg=float(row["food_waste_kg"]) if row.get("food_waste_kg") else None,
                notes=row.get("notes", "[Sample/Synthetic Data - 35 Hostel Residents]"),
            )
            rec.calculate_waste()
            records_to_insert.append(rec)

        db.session.bulk_save_objects(records_to_insert)
        db.session.commit()
        print(f"✅ Successfully inserted {len(records_to_insert)} sample weight-based (kg) records for 35 hostel students.")

        # Seed default settings cleanly
        SystemSetting.set("resident_students", str(DEFAULT_RESIDENT_STUDENTS), "Hostel resident count represented by mess logs")
        SystemSetting.set("food_cost_per_kg", "60.00", "Average institutional food preparation cost per kg (INR)")
        SystemSetting.set("baseline_cutoff_date", "2026-11-01", "Cutoff date separating baseline manual period from tracking period")

        # Create initial surplus advisories for high-waste records (>= 2.5 kg)
        surplus_records = (
            MessRecord.query.filter(MessRecord.food_waste_kg >= SURPLUS_THRESHOLD_KG)
            .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
            .limit(15)
            .all()
        )
        created_adv = 0
        for s_rec in surplus_records:
            exists = SurplusAdvisory.query.filter_by(record_id=s_rec.id).first()
            if not exists:
                advisory = SurplusAdvisory(
                    record_id=s_rec.id,
                    date=s_rec.record_date,
                    meal_type=s_rec.meal_type,
                    surplus_kg=s_rec.food_waste_kg,
                    status="Pending Review",
                    food_safety_verified=False,
                    advisory_notes=(
                        f"[Sample/Synthetic Data] Leftover batch ({s_rec.food_waste_kg:.2f} kg) for {s_rec.menu_name}. "
                        "Verify food temperature & hygiene before donation."
                    ),
                )
                db.session.add(advisory)
                created_adv += 1

        db.session.commit()
        print(f"✅ Created {created_adv} initial surplus advisories (>= {SURPLUS_THRESHOLD_KG} kg threshold).")


if __name__ == "__main__":
    generate_35_student_dataset()
    seed_database(force_reset="--reset" in sys.argv)
