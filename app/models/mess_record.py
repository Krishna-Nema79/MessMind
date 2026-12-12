"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: app/models/mess_record.py
Description: SQLAlchemy ORM models using direct weight-based measurement (kg)
for Breakfast, Lunch, Snacks, and Dinner across a 35-student hostel mess.
=============================================================================
"""

from datetime import datetime, timezone
from app.extensions import db

VALID_MEAL_SESSIONS = ("Breakfast", "Lunch", "Snacks", "Dinner")
DEFAULT_RESIDENT_STUDENTS = 35
SURPLUS_THRESHOLD_KG = 2.5


def get_utc_now():
    """Returns current UTC timestamp in a Python 3.14+ compliant manner."""
    return datetime.now(timezone.utc)


class MessRecord(db.Model):
    """Daily meal record measuring food prepared, food served, and actual leftover waste in kg."""
    __tablename__ = "mess_records"
    __table_args__ = (
        db.CheckConstraint("food_prepared_kg >= 0", name="chk_prepared_kg_nonneg"),
        db.CheckConstraint("food_served_kg IS NULL OR food_served_kg >= 0", name="chk_served_kg_nonneg"),
        db.CheckConstraint("food_waste_kg IS NULL OR food_waste_kg >= 0", name="chk_waste_kg_nonneg"),
        db.CheckConstraint("resident_students >= 0", name="chk_residents_nonneg"),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    record_date = db.Column(db.Date, nullable=False, index=True)
    day_of_week = db.Column(db.String(20), nullable=False)
    meal_type = db.Column(db.String(20), nullable=False, index=True)  # Breakfast, Lunch, Snacks, Dinner
    menu_name = db.Column(db.String(100), nullable=False)
    resident_students = db.Column(db.Integer, nullable=False, default=DEFAULT_RESIDENT_STUDENTS)

    # Weight-based metrics (kilograms)
    food_prepared_kg = db.Column(db.Float, nullable=False)
    food_served_kg = db.Column(db.Float, nullable=True)     # Optional: if applicable / measured
    food_waste_kg = db.Column(db.Float, nullable=True)      # Primary metric: actual measured leftover food weight (kg)
    waste_percentage = db.Column(db.Float, nullable=True)   # (food_waste_kg / food_prepared_kg) * 100

    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    def calculate_waste(self):
        """
        Calculates waste_percentage directly from actual measured food_waste_kg.
        Food Waste (kg) = Actual measured leftover food weight (kg), NOT derived
        from student headcount or skipped meals.
        If food_waste_kg is None (meal ongoing), waste_percentage remains None.
        """
        if self.food_prepared_kg is not None:
            self.food_prepared_kg = round(max(0.0, float(self.food_prepared_kg)), 2)

        if self.food_served_kg is not None:
            self.food_served_kg = round(max(0.0, float(self.food_served_kg)), 2)

        if self.food_waste_kg is not None and self.food_prepared_kg is not None:
            self.food_waste_kg = round(max(0.0, float(self.food_waste_kg)), 2)
            if self.food_prepared_kg > 0:
                pct = (self.food_waste_kg / self.food_prepared_kg) * 100.0
                self.waste_percentage = round(min(100.0, max(0.0, pct)), 2)
            else:
                self.waste_percentage = 0.0
        else:
            self.food_waste_kg = None
            self.waste_percentage = None

    def to_dict(self):
        return {
            "id": self.id,
            "record_date": self.record_date.isoformat() if self.record_date else None,
            "day_of_week": self.day_of_week,
            "meal_type": self.meal_type,
            "menu_name": self.menu_name,
            "resident_students": self.resident_students,
            "food_prepared_kg": self.food_prepared_kg,
            "food_served_kg": self.food_served_kg,
            "food_waste_kg": self.food_waste_kg,
            "waste_percentage": self.waste_percentage,
            "notes": self.notes,
        }


class SurplusAdvisory(db.Model):
    """Advisory records for high leftover food batches (>= 2.5 kg) requiring manual safety verification."""
    __tablename__ = "surplus_advisories"
    __table_args__ = (
        db.CheckConstraint("surplus_kg >= 0", name="chk_surplus_kg_nonneg"),
    )

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    record_id = db.Column(db.Integer, db.ForeignKey("mess_records.id", ondelete="SET NULL"), nullable=True)
    record = db.relationship("MessRecord", backref=db.backref("surplus_advisories", lazy="dynamic"))
    date = db.Column(db.Date, nullable=False)
    meal_type = db.Column(db.String(20), nullable=False)
    surplus_kg = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(50), default="Pending Review")
    food_safety_verified = db.Column(db.Boolean, default=False)
    verified_by = db.Column(db.String(100), nullable=True)
    recipient_organization = db.Column(db.String(150), nullable=True)
    advisory_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=get_utc_now)

    def to_dict(self):
        return {
            "id": self.id,
            "record_id": self.record_id,
            "date": self.date.isoformat() if self.date else None,
            "meal_type": self.meal_type,
            "surplus_kg": self.surplus_kg,
            "status": self.status,
            "food_safety_verified": self.food_safety_verified,
            "verified_by": self.verified_by,
            "recipient_organization": self.recipient_organization,
            "advisory_notes": self.advisory_notes,
        }


class SystemSetting(db.Model):
    """Persistent application settings for baseline cutoff date, food cost per kg, and environmental factors."""
    __tablename__ = "system_settings"

    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime, default=get_utc_now, onupdate=get_utc_now)

    @classmethod
    def get(cls, key: str, default: str = "") -> str:
        """Retrieves a setting value by key, returning default if absent."""
        try:
            setting = cls.query.filter_by(key=key).first()
            return setting.value if setting else default
        except Exception:
            return default

    @classmethod
    def set(cls, key: str, value: str, description: str = None):
        """Sets or updates a setting value."""
        setting = cls.query.filter_by(key=key).first()
        if not setting:
            setting = cls(key=key, value=str(value), description=description)
            db.session.add(setting)
        else:
            setting.value = str(value)
            if description:
                setting.description = description
        db.session.commit()
        return setting

    @classmethod
    def get_all(cls) -> dict:
        """Returns all settings as a dictionary."""
        try:
            return {s.key: s.value for s in cls.query.all()}
        except Exception:
            return {}

    def to_dict(self):
        return {
            "key": self.key,
            "value": self.value,
            "description": self.description,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
