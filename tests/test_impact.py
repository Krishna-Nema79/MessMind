"""
=============================================================================
AI-POWERED FOOD WASTE PREDICTION SYSTEM
Test Suite: tests/test_impact.py
Description: Comprehensive unit and integration tests for Food Waste Reduction
Tracking, Baseline Configurations, Cost Calculations, Environmental Metrics,
and Impact API / UI Endpoints.
=============================================================================
"""

import pytest
from datetime import date, datetime
from app import create_app
from app.config import Config
from app.extensions import db
from app.models.mess_record import MessRecord, SystemSetting
from app.services.impact_tracker import ImpactTracker


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    WTF_CSRF_ENABLED = False


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def populated_db(app):
    """Seeds baseline records (high waste) and system period records (low waste)."""
    with app.app_context():
        # Baseline Records (Before 2026-11-01) - ~25% waste
        for i in range(1, 11):
            r = MessRecord(
                record_date=date(2026, 10, i),
                day_of_week="Monday" if i % 2 == 0 else "Friday",
                meal_type="Lunch" if i % 2 == 0 else "Dinner",
                menu_name="Dal Makhani & Rice" if i % 2 == 0 else "Chole Bhature",
                attendance=500,
                prepared_meals=500,
                consumed_meals=375,  # 125 wasted = 25% waste
                predicted_meals=None,
            )
            r.calculate_waste()
            db.session.add(r)

        # Implementation Period Records (On/After 2026-11-01) - AI assisted, ~5% waste
        for i in range(1, 6):
            r = MessRecord(
                record_date=date(2026, 11, i),
                day_of_week="Tuesday",
                meal_type="Lunch",
                menu_name="Veg Biryani",
                attendance=500,
                prepared_meals=480,
                consumed_meals=456,  # 24 wasted = 5% waste
                predicted_meals=475,
            )
            r.calculate_waste()
            db.session.add(r)

        db.session.commit()
        yield db


# =============================================================================
# 1. SYSTEM SETTING MODEL TESTS
# =============================================================================

def test_system_setting_crud(app):
    with app.app_context():
        # Set new setting
        s = SystemSetting.set("test_key", "test_val", "Test Description")
        assert s.key == "test_key"
        assert s.value == "test_val"

        # Get existing setting
        val = SystemSetting.get("test_key")
        assert val == "test_val"

        # Get non-existent setting returns default
        missing = SystemSetting.get("missing_key", "default_val")
        assert missing == "default_val"

        # Update existing setting
        s_up = SystemSetting.set("test_key", "new_val")
        assert s_up.value == "new_val"
        assert SystemSetting.get("test_key") == "new_val"


# =============================================================================
# 2. IMPACT TRACKER SERVICE TESTS
# =============================================================================

def test_impact_tracker_settings_defaults(app):
    with app.app_context():
        settings = ImpactTracker.get_settings()
        assert settings["food_cost_per_kg"] == 60.0
        assert settings["meal_weight_kg"] == 0.45
        assert settings["co2_factor"] == 2.5
        assert settings["water_factor"] == 1000.0


def test_impact_tracker_update_settings(app):
    with app.app_context():
        updated = ImpactTracker.update_settings({
            "food_cost_per_kg": 75.5,
            "meal_weight_kg": 0.50,
            "baseline_cutoff_date": "2026-10-15",
        })
        assert updated["food_cost_per_kg"] == 75.5
        assert updated["meal_weight_kg"] == 0.50
        assert updated["baseline_cutoff_date"] == "2026-10-15"


def test_calculate_summary_with_real_reduction(populated_db):
    summary = ImpactTracker.calculate_summary()
    assert summary["baseline"]["available"] is True
    assert summary["baseline"]["record_count"] == 10
    assert summary["baseline"]["waste_percentage"] == 25.0

    assert summary["current"]["record_count"] == 5
    assert summary["current"]["waste_percentage"] == 5.0

    # Waste reduction: ((25% - 5%) / 25%) * 100 = 80.0%
    assert summary["reduction_percentage"] == 80.0

    # Expected waste at baseline rate (25% of 5 * 480 = 2400): 600 meals
    # Actual current waste: 5 * 24 = 120 meals
    # Meals saved: 600 - 120 = 480 meals
    assert summary["meals_saved"] == 480

    # Food saved in kg: 480 * 0.45 = 216.0 kg
    assert summary["total_food_saved_kg"] == 216.0

    # Total money saved: 216.0 kg * ₹60/kg = ₹12,960.00
    assert summary["total_money_saved"] == 12960.00

    # Environmental metrics
    assert summary["co2_prevented_kg"] == round(216.0 * 2.5, 1)
    assert summary["water_conserved_liters"] == round(216.0 * 1000.0, 0)
    assert summary["landfill_diverted_kg"] == 216.0


def test_calculate_summary_zero_baseline(app):
    """Handles empty database gracefully without division by zero."""
    with app.app_context():
        summary = ImpactTracker.calculate_summary()
        assert summary["baseline"]["available"] is False
        assert summary["reduction_percentage"] == 0.0
        assert summary["meals_saved"] == 0
        assert summary["total_food_saved_kg"] == 0.0
        assert summary["total_money_saved"] == 0.0


def test_charts_data_structure(populated_db):
    charts = ImpactTracker.get_charts_data()
    assert "baseline_vs_current" in charts
    assert "weekly_reduction" in charts
    assert "monthly_reduction" in charts
    assert "actual_vs_predicted" in charts

    # Chart 1: Baseline vs Current
    b_vs_c = charts["baseline_vs_current"]
    assert b_vs_c["labels"] == ["Breakfast", "Lunch", "Dinner"]
    assert len(b_vs_c["baseline_rates"]) == 3
    assert len(b_vs_c["current_rates"]) == 3

    # Chart 2: Weekly reduction
    wk = charts["weekly_reduction"]
    assert len(wk["labels"]) > 0
    assert len(wk["actual_waste_kg"]) == len(wk["labels"])

    # Chart 4: Prepared vs Consumed Meals
    assert "prep_vs_consumed" in charts
    pvc = charts["prep_vs_consumed"]
    assert len(pvc["prepared_meals"]) > 0
    assert len(pvc["consumed_meals"]) > 0
    assert len(pvc["wasted_meals"]) > 0


def test_insights_generation(populated_db):
    insights = ImpactTracker.get_insights()
    assert "highest_waste_meal" in insights
    assert "highest_waste_day" in insights
    assert "top_wasted_menus" in insights
    assert "prediction_impact_note" in insights
    assert len(insights["top_wasted_menus"]) > 0


# =============================================================================
# 3. API ENDPOINTS TESTS
# =============================================================================

def test_api_impact_summary(client, populated_db):
    res = client.get("/api/impact/summary")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "success"
    assert "reduction_percentage" in data["data"]
    assert data["data"]["reduction_percentage"] == 80.0


def test_api_impact_charts(client, populated_db):
    res = client.get("/api/impact/charts")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "success"
    assert "charts" in data
    assert "baseline_vs_current" in data["charts"]


def test_api_impact_insights(client, populated_db):
    res = client.get("/api/impact/insights")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "success"
    assert "insights" in data


def test_api_impact_settings_get_and_post(client, app):
    # GET settings
    get_res = client.get("/api/impact/settings")
    assert get_res.status_code == 200
    assert get_res.get_json()["status"] == "success"

    # POST settings update
    post_res = client.post("/api/impact/settings", json={
        "food_cost_per_kg": 80.0,
        "baseline_cutoff_date": "2026-11-15"
    })
    assert post_res.status_code == 200
    updated = post_res.get_json()["settings"]
    assert updated["food_cost_per_kg"] == 80.0
    assert updated["baseline_cutoff_date"] == "2026-11-15"


def test_api_export_impact_csv(client, populated_db):
    res = client.get("/api/export-impact-report")
    assert res.status_code == 200
    assert "text/csv" in res.content_type
    content = res.get_data(as_text=True)
    assert "MESSMIND - FOOD WASTE REDUCTION & IMPACT AUDIT REPORT" in content
    assert "Predict Better. Prepare Smarter. Waste Less." in content
    assert "Food Waste Reduction" in content
    assert "Total Food Saved" in content
    assert "Estimated Money Saved" in content


# =============================================================================
# 4. UI PAGES INTEGRATION TESTS
# =============================================================================

def test_dashboard_impact_section_rendered(client, populated_db):
    res = client.get("/dashboard")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Food Waste Impact &amp; Reduction Overview" in html or "Food Waste Impact & Reduction Overview" in html
    assert "Predict Better. Prepare Smarter. Waste Less." in html
    assert "Waste Reduction (%)" in html
    assert "Total Food Saved" in html
    assert "Estimated Money Saved" in html
    assert "baselineVsCurrentChart" in html
    assert "weeklyReductionChart" in html
    assert "monthlyReductionChart" in html
    assert "actualVsPredictedChart" in html


def test_analytics_impact_integration(client, populated_db):
    res = client.get("/analytics")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Before vs. After Implementation Analysis" in html
    assert "Cost Savings Calculator" in html
    assert "Environmental Impact" in html
    assert "Automated Food Waste Insights" in html


def test_analytics_date_filtering(client, populated_db):
    res = client.get("/analytics?start_date=2026-11-01&end_date=2026-11-05")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Before vs. After Implementation Analysis" in html


def test_printable_impact_report_page(client, populated_db):
    res = client.get("/impact-report")
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "MessMind Food Waste Audit Report" in html
    assert "PREDICT BETTER. PREPARE SMARTER. WASTE LESS." in html
    assert "Operational Baseline vs. Implementation Period Comparison" in html
    assert "Financial Savings &amp; Environmental Impact" in html or "Financial Savings & Environmental Impact" in html
    assert "Mess Supervisor / In-Charge" in html


def test_charts_and_reports_date_filtering(client, populated_db):
    # 1. /api/impact/charts with date range
    res = client.get("/api/impact/charts?start_date=2026-11-01&end_date=2026-11-03")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] == "success"
    assert "baseline_vs_current" in data["charts"]

    # 2. /api/analytics-charts with date range
    res2 = client.get("/api/analytics-charts?start_date=2026-11-01&end_date=2026-11-03")
    assert res2.status_code == 200
    data2 = res2.get_json()
    assert "menu_analysis" in data2
    assert "trend" in data2

    # 3. /impact-report with date range
    res3 = client.get("/impact-report?start_date=2026-11-01&end_date=2026-11-03")
    assert res3.status_code == 200

    # 4. /api/export-impact-report with date range
    res4 = client.get("/api/export-impact-report?start_date=2026-11-01&end_date=2026-11-03")
    assert res4.status_code == 200
    assert "text/csv" in res4.content_type


# =============================================================================
# 5. QA EXCLUSION & PRECISION AUDIT TESTS
# =============================================================================

def test_qa_record_property_and_exclusion(app):
    """Verify that synthetic QA stress-test records are detected and excluded from impact metrics."""
    with app.app_context():
        # Regular operational record
        normal_rec = MessRecord(
            id=10,
            record_date=date(2026, 11, 20),
            day_of_week="Friday",
            meal_type="Lunch",
            menu_name="Normal Meal",
            attendance=400,
            prepared_meals=450,
            consumed_meals=410,
        )
        assert normal_rec.is_qa_record is False

        # Synthetic QA record with id 186
        qa_rec_186 = MessRecord(
            id=186,
            record_date=date(2026, 11, 14),
            day_of_week="Saturday",
            meal_type="Lunch",
            menu_name="Synthetic Stress Test 186",
            attendance=1200,
            prepared_meals=1500,
            consumed_meals=900,
        )
        assert qa_rec_186.is_qa_record is True

        # Outlier QA record with prepared_meals > 1000
        qa_rec_outlier = MessRecord(
            id=999,
            record_date=date(2026, 11, 21),
            day_of_week="Saturday",
            meal_type="Lunch",
            menu_name="Stress Load Test",
            attendance=1100,
            prepared_meals=1200,
            consumed_meals=800,
        )
        assert qa_rec_outlier.is_qa_record is True


def test_qa_record_does_not_distort_summary(populated_db):
    """Verify adding Record #186 to DB does NOT affect operational impact summary."""
    # Summary before adding QA record: 80.0% reduction
    summary_before = ImpactTracker.calculate_summary()
    assert summary_before["reduction_percentage"] == 80.0

    # Add Record #186 (synthetic QA record with massive waste: 1500 prep, 600 waste)
    qa_rec = MessRecord(
        id=186,
        record_date=date(2026, 11, 4),
        day_of_week="Wednesday",
        meal_type="Dinner",
        menu_name="QA Synthetic Test Meal",
        attendance=1000,
        prepared_meals=1500,
        consumed_meals=900,
    )
    qa_rec.calculate_waste()
    db.session.add(qa_rec)
    db.session.commit()

    # Summary after adding QA record must remain exactly 80.0% (excluded)
    summary_after = ImpactTracker.calculate_summary()
    assert summary_after["reduction_percentage"] == 80.0
    assert summary_after["current"]["prepared_meals"] == summary_before["current"]["prepared_meals"]
    assert summary_after["current"]["wasted_meals"] == summary_before["current"]["wasted_meals"]


def test_weighted_reduction_formula_full_precision(app):
    """
    Verify full-precision weighted waste reduction formula:
    R_base = Total Baseline Waste / Total Baseline Prepared
    R_curr = Total Current Waste / Total Current Prepared
    Reduction % = ((R_base - R_curr) / R_base) * 100
    """
    with app.app_context():
        # Baseline: 500 prep, 125 waste -> 25.0%
        r_base = MessRecord(
            record_date=date(2026, 10, 1),
            day_of_week="Thursday",
            meal_type="Lunch",
            menu_name="Base Meal",
            attendance=500,
            prepared_meals=500,
            consumed_meals=375,
        )
        r_base.calculate_waste()
        db.session.add(r_base)

        # Current: 600 prep, 90 waste -> 15.0%
        r_curr = MessRecord(
            record_date=date(2026, 11, 2),
            day_of_week="Monday",
            meal_type="Lunch",
            menu_name="Current Meal",
            attendance=550,
            prepared_meals=600,
            consumed_meals=510,
        )
        r_curr.calculate_waste()
        db.session.add(r_curr)
        db.session.commit()

        summary = ImpactTracker.calculate_summary()
        # Reduction: ((25% - 15%) / 25%) * 100 = 40.0%
        assert summary["reduction_percentage"] == 40.0
        # Expected waste at baseline rate: 600 * 0.25 = 150 meals
        # Actual waste: 90 meals
        # Meals saved: 150 - 90 = 60 meals
        assert summary["meals_saved"] == 60
        # Food saved: 60 * 0.45 kg = 27.0 kg
        assert summary["total_food_saved_kg"] == 27.0
        assert summary["assumption_notes"]["portion_weight_assumed_kg"] == 0.45
        assert summary["assumption_notes"]["is_estimate"] is True
