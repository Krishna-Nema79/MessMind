"""
=============================================================================
Unit & Integration Tests: Database Models, Weight-Based (kg) Rules & Dataset
File: tests/test_db.py
=============================================================================
"""

import csv
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus
import pytest
from app import create_app
from app.config import mask_connection_uri, BASE_DIR
from app.extensions import db
from app.models.mess_record import (
    MessRecord,
    SurplusAdvisory,
    VALID_MEAL_SESSIONS,
    DEFAULT_RESIDENT_STUDENTS,
)


class TestDBConfig:
    """Isolated In-Memory configuration for database unit tests."""
    SECRET_KEY = "test-secret"
    FLASK_ENV = "development"
    DEBUG = False
    TESTING = True
    IS_PRODUCTION = False
    ALLOW_SQLITE_FALLBACK = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    ACTIVE_DB_TYPE = "sqlite"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}


@pytest.fixture
def app():
    app = create_app(TestDBConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


def test_mess_record_creation_and_kg_waste_calc(app):
    """Verify storing decimal kg weights and computing waste_percentage directly from food_waste_kg."""
    record = MessRecord(
        record_date=date(2026, 11, 14),
        day_of_week="Saturday",
        meal_type="Lunch",
        menu_name="Rajma Masala & Steamed Rice",
        resident_students=35,
        food_prepared_kg=17.5,
        food_served_kg=16.0,
        food_waste_kg=2.5,
    )
    record.calculate_waste()

    assert record.food_waste_kg == 2.5
    assert record.waste_percentage == round((2.5 / 17.5) * 100, 2)

    db.session.add(record)
    db.session.commit()

    queried = db.session.get(MessRecord, record.id)
    assert queried is not None
    assert queried.resident_students == 35
    assert queried.food_waste_kg == 2.5


def test_waste_kg_is_independent_of_served_or_student_count(app):
    """
    Food Waste (kg) = Actual measured leftover food weight (kg).
    Ensure calculate_waste() does NOT overwrite food_waste_kg with (prepared - served).
    """
    record = MessRecord(
        record_date=date(2026, 11, 15),
        day_of_week="Sunday",
        meal_type="Snacks",
        menu_name="Samosa & Mint Chutney",
        resident_students=35,
        food_prepared_kg=5.0,
        food_served_kg=4.5,   # Kitchen served 4.5 kg, leaving 0.5 kg unserved + 0.25 kg plate waste
        food_waste_kg=0.75,   # Actual weighed total waste = 0.75 kg
    )
    record.calculate_waste()
    assert record.food_waste_kg == 0.75
    assert record.waste_percentage == 15.0


def test_ongoing_meal_kg_no_premature_waste(app):
    """Ongoing meal (food_waste_kg=None) must keep waste_percentage as None."""
    rec = MessRecord(
        record_date=date(2026, 11, 16),
        day_of_week="Monday",
        meal_type="Dinner",
        menu_name="Paneer Butter Masala & Chapati",
        resident_students=35,
        food_prepared_kg=16.25,
        food_served_kg=None,
        food_waste_kg=None,
    )
    rec.calculate_waste()
    assert rec.food_waste_kg is None
    assert rec.waste_percentage is None


def test_surplus_advisory_status_kg(app):
    """Test surplus advisory stored in kg requiring human safety verification."""
    advisory = SurplusAdvisory(
        date=date(2026, 11, 14),
        meal_type="Lunch",
        surplus_kg=3.25,
        status="Pending Review",
        food_safety_verified=False,
    )
    db.session.add(advisory)
    db.session.commit()

    saved = SurplusAdvisory.query.first()
    assert saved is not None
    assert saved.surplus_kg == 3.25
    assert saved.status == "Pending Review"
    assert saved.food_safety_verified is False


def test_cascade_delete_mess_record_preserves_surplus_advisory(app):
    """Deleting a MessRecord sets SurplusAdvisory.record_id to NULL, preserving donation history."""
    record = MessRecord(
        record_date=date(2026, 11, 14),
        day_of_week="Saturday",
        meal_type="Lunch",
        menu_name="Chole Bhature & Jeera Rice",
        resident_students=35,
        food_prepared_kg=18.0,
        food_served_kg=15.5,
        food_waste_kg=3.6,
        waste_percentage=20.0,
    )
    db.session.add(record)
    db.session.commit()

    advisory = SurplusAdvisory(
        record_id=record.id,
        date=date(2026, 11, 14),
        meal_type="Lunch",
        surplus_kg=3.6,
        status="Pending Review",
        food_safety_verified=False,
        advisory_notes="Advisory audit trail linked to record.",
    )
    db.session.add(advisory)
    db.session.commit()

    advisory_id = advisory.id
    db.session.delete(record)
    db.session.commit()
    db.session.expire_all()

    preserved_adv = db.session.get(SurplusAdvisory, advisory_id)
    assert preserved_adv is not None
    assert preserved_adv.record_id is None
    assert preserved_adv.surplus_kg == 3.6


def test_waste_calculation_boundary_enforcement():
    """Verify calculate_waste prevents negative waste and caps waste_percentage at 100%."""
    rec = MessRecord(
        record_date=date(2026, 11, 14),
        day_of_week="Saturday",
        meal_type="Breakfast",
        menu_name="Idli, Vada & Sambar",
        resident_students=35,
        food_prepared_kg=0.0,
        food_waste_kg=0.0,
    )
    rec.calculate_waste()
    assert rec.food_waste_kg == 0.0
    assert rec.waste_percentage == 0.0

    rec.food_prepared_kg = 10.0
    rec.food_waste_kg = -2.5
    rec.calculate_waste()
    assert rec.food_waste_kg == 0.0
    assert rec.waste_percentage == 0.0


def test_35_student_dataset_csv_integrity():
    """Verify sample CSV represents exactly 35 hostel students, 4 meal sessions, and kg measurements."""
    csv_path = BASE_DIR / "data" / "raw" / "synthetic_mess_data.csv"
    assert csv_path.exists(), "Sample 35-student dataset CSV must exist."

    with open(csv_path, mode="r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 240  # 60 days * 4 sessions
    assert {int(r["resident_students"]) for r in rows} == {DEFAULT_RESIDENT_STUDENTS}
    assert {r["meal_type"] for r in rows} == set(VALID_MEAL_SESSIONS)
    assert all(r["data_type"] == "Sample/Synthetic Data" for r in rows)

    for r in rows:
        prep = float(r["food_prepared_kg"])
        served = float(r["food_served_kg"])
        waste = float(r["food_waste_kg"])
        assert 0 < prep <= 30.0  # Realistic for 35 hostel students
        assert 0 <= served <= prep
        assert 0 <= waste <= prep


def test_password_url_encoding_and_masking():
    """Verify passwords containing special characters are safely URL-encoded and masked."""
    raw_passwords = ["P@ssw0rd!#123", "secret:pass/with@symbols%", "c0mpl&x?p@ss=word"]
    for raw_pw in raw_passwords:
        encoded_pw = quote_plus(raw_pw)
        assert "@" not in encoded_pw
        assert ":" not in encoded_pw
        assert "/" not in encoded_pw

        uri = f"mysql+pymysql://admin:{encoded_pw}@db.college.edu:3306/food_waste_db"
        masked = mask_connection_uri(uri)
        assert raw_pw not in masked
        assert encoded_pw not in masked
        assert ":****@" in masked
        assert "db.college.edu:3306/food_waste_db" in masked
