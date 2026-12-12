"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Test Suite: tests/test_impact.py
Description: Weight-based (kg) Impact Tracking, Cost Savings, Environmental
Metrics, 4-Session Chart Datasets, and Audit Export Tests.
=============================================================================
"""

import pytest
from datetime import date
from app import create_app
from app.config import Config
from app.extensions import db
from app.models.mess_record import MessRecord, SystemSetting, VALID_MEAL_SESSIONS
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
    """Seeds weight-based baseline records (25% waste) and current records (10% waste) for 35 students."""
    with app.app_context():
        # Baseline Records (Before 2026-11-01): 10 sessions * 16.0 kg = 160.0 kg prep, 40.0 kg waste (25%)
        for i in range(1, 11):
            session = ("Breakfast", "Lunch", "Snacks", "Dinner")[i % 4]
            r = MessRecord(
                record_date=date(2026, 10, i),
                day_of_week="Monday" if i % 2 == 0 else "Friday",
                meal_type=session,
                menu_name="Dal Makhani, Roti & Rice" if i % 2 == 0 else "Upma & Coconut Chutney",
                resident_students=35,
                food_prepared_kg=16.0,
                food_served_kg=13.5,
                food_waste_kg=4.0,  # 25.0%
            )
            r.calculate_waste()
            db.session.add(r)

        # Current Period Records (On/After 2026-11-01): 5 sessions * 16.0 kg = 80.0 kg prep, 8.0 kg waste (10%)
        for i in range(1, 6):
            session = ("Breakfast", "Lunch", "Snacks", "Dinner")[i % 4]
            r = MessRecord(
                record_date=date(2026, 11, i),
                day_of_week="Tuesday",
                meal_type=session,
                menu_name="Veg Biryani & Raita",
                resident_students=35,
                food_prepared_kg=16.0,
                food_served_kg=15.0,
                food_waste_kg=1.6,  # 10.0%
            )
            r.calculate_waste()
            db.session.add(r)

        db.session.commit()
        yield db


def test_system_setting_crud(app):
    with app.app_context():
        s = SystemSetting.set("test_key", "test_val", "Test Description")
        assert s.key == "test_key"
        assert s.value == "test_val"
        assert SystemSetting.get("test_key") == "test_val"
        assert SystemSetting.get("missing_key", "default_val") == "default_val"

        SystemSetting.set("test_key", "new_val")
        assert SystemSetting.get("test_key") == "new_val"


def test_impact_tracker_settings_defaults(app):
    with app.app_context():
        settings = ImpactTracker.get_settings()
        assert settings["food_cost_per_kg"] == 60.0
        assert settings["co2_factor"] == 2.5
        assert settings["water_factor"] == 1000.0
        assert settings["resident_students"] == 35


def test_impact_tracker_update_settings(app):
    with app.app_context():
        updated = ImpactTracker.update_settings({
            "food_cost_per_kg": 75.5,
            "baseline_cutoff_date": "2026-10-15",
            "resident_students": 35,
        })
        assert updated["food_cost_per_kg"] == 75.5
        assert updated["baseline_cutoff_date"] == "2026-10-15"
        assert updated["resident_students"] == 35


def test_calculate_summary_with_kg_reduction(populated_db):
    summary = ImpactTracker.calculate_summary()
    assert summary["baseline"]["available"] is True
    assert summary["baseline"]["record_count"] == 10
    assert summary["baseline"]["waste_percentage"] == 25.0
    assert summary["baseline"]["waste_kg"] == 40.0
    assert summary["baseline"]["avg_waste_per_meal_kg"] == 4.0

    assert summary["current"]["record_count"] == 5
    assert summary["current"]["waste_percentage"] == 10.0
    assert summary["current"]["waste_kg"] == 8.0
    assert summary["current"]["avg_waste_per_meal_kg"] == 1.6

    # Waste reduction: ((25% - 10%) / 25%) * 100 = 60.0%
    assert summary["reduction_percentage"] == 60.0

    # Expected waste at 25% of 80.0 kg = 20.0 kg; Actual = 8.0 kg; Saved = 12.0 kg
    assert summary["total_food_saved_kg"] == 12.0
    assert summary["total_money_saved"] == round(12.0 * 60.0, 2)
    assert summary["co2_prevented_kg"] == round(12.0 * 2.5, 2)
    assert summary["water_conserved_liters"] == round(12.0 * 1000.0, 0)


def test_calculate_summary_zero_baseline(app):
    with app.app_context():
        summary = ImpactTracker.calculate_summary()
        assert summary["baseline"]["available"] is False
        assert summary["reduction_percentage"] == 0.0
        assert summary["total_food_saved_kg"] == 0.0
        assert summary["total_money_saved"] == 0.0
        assert summary["avg_waste_per_meal_kg"] == 0.0


def test_charts_data_structure_4_sessions_kg(populated_db):
    charts = ImpactTracker.get_charts_data()
    assert "baseline_vs_current" in charts
    assert "weekly_reduction" in charts
    assert "monthly_reduction" in charts
    assert "prep_vs_waste" in charts

    b_vs_c = charts["baseline_vs_current"]
    assert b_vs_c["labels"] == list(VALID_MEAL_SESSIONS)
    assert len(b_vs_c["baseline_rates"]) == 4
    assert len(b_vs_c["current_rates"]) == 4

    wk = charts["weekly_reduction"]
    assert len(wk["labels"]) > 0
    assert len(wk["actual_waste_kg"]) == len(wk["labels"])

    pvw = charts["prep_vs_waste"]
    assert len(pvw["prepared_kg"]) > 0
    assert len(pvw["waste_kg"]) > 0


def test_insights_generation_kg(populated_db):
    insights = ImpactTracker.get_insights()
    assert "highest_waste_meal" in insights
    assert "highest_waste_meal_kg" in insights
    assert "highest_waste_day" in insights
    assert "top_wasted_menus" in insights
    assert "portioning_impact_note" in insights
    assert len(insights["top_wasted_menus"]) > 0
    assert "total_waste_kg" in insights["top_wasted_menus"][0]
    assert "avg_waste_kg" in insights["top_wasted_menus"][0]


def test_api_impact_endpoints(client, populated_db):
    res_sum = client.get("/api/impact/summary")
    assert res_sum.status_code == 200
    assert res_sum.get_json()["data"]["reduction_percentage"] == 60.0

    res_charts = client.get("/api/impact/charts")
    assert res_charts.status_code == 200
    assert "baseline_vs_current" in res_charts.get_json()["charts"]

    res_ins = client.get("/api/impact/insights")
    assert res_ins.status_code == 200
    assert "insights" in res_ins.get_json()


def test_api_impact_settings_get_and_post(client, app):
    get_res = client.get("/api/impact/settings")
    assert get_res.status_code == 200

    post_res = client.post("/api/impact/settings", json={
        "food_cost_per_kg": 80.0,
        "baseline_cutoff_date": "2026-11-15",
    })
    assert post_res.status_code == 200
    updated = post_res.get_json()["settings"]
    assert updated["food_cost_per_kg"] == 80.0
    assert updated["baseline_cutoff_date"] == "2026-11-15"


def test_api_export_impact_csv_kg(client, populated_db):
    res = client.get("/api/export-impact-report")
    assert res.status_code == 200
    assert "text/csv" in res.content_type
    content = res.get_data(as_text=True)
    assert "MESSMIND - WEIGHT-BASED (KG) FOOD WASTE AUDIT REPORT" in content
    assert "35 Resident Students" in content
    assert "Total Food Saved" in content
    assert "Average Waste per Meal" in content


def test_dashboard_and_analytics_kg_rendering(client, populated_db):
    res_dash = client.get("/dashboard")
    assert res_dash.status_code == 200
    html = res_dash.get_data(as_text=True)
    assert "Total Food Prepared" in html
    assert "Total Food Waste" in html
    assert "Avg Waste per Meal" in html
    assert "35 Residents" in html
    assert "Snacks" in html

    res_an = client.get("/analytics?start_date=2026-11-01&end_date=2026-11-05")
    assert res_an.status_code == 200
    an_html = res_an.get_data(as_text=True)
    assert "Before vs. After Implementation Analysis (kg)" in an_html
    assert "Cost Savings Calculator" in an_html

    res_rep = client.get("/impact-report")
    assert res_rep.status_code == 200
    rep_html = res_rep.get_data(as_text=True)
    assert "MessMind Food Waste Audit Report (kg)" in rep_html
    assert "35 Residents" in rep_html
