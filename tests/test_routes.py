"""
=============================================================================
Unit & Integration Tests: Flask Routes, Weight-Based Validation & DB Governance
File: tests/test_routes.py
=============================================================================
"""

from datetime import date
import pytest
from app import create_app
from app.config import BASE_DIR
from app.extensions import db
from app.models.mess_record import MessRecord, SurplusAdvisory


class TestRoutesConfig:
    """Isolated In-Memory configuration for route and integration testing."""
    SECRET_KEY = "test-routes-secret"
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
def client():
    app = create_app(TestRoutesConfig)
    app.config.update({
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
    })
    with app.app_context():
        rec = MessRecord(
            record_date=date(2026, 11, 14),
            day_of_week="Saturday",
            meal_type="Lunch",
            menu_name="Rajma Masala & Steamed Rice",
            resident_students=35,
            food_prepared_kg=17.5,
            food_served_kg=15.8,
            food_waste_kg=2.75,
            waste_percentage=15.71,
            notes="Initial sample test record",
        )
        db.session.add(rec)
        db.session.commit()

        adv = SurplusAdvisory(
            record_id=rec.id,
            date=date(2026, 11, 14),
            meal_type="Lunch",
            surplus_kg=2.75,
            status="Pending Review",
            food_safety_verified=False,
            recipient_organization="Robin Hood Army",
        )
        db.session.add(adv)
        db.session.commit()

        with app.test_client() as client:
            yield client
            db.session.remove()
            db.drop_all()


def test_root_redirects_to_dashboard(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/dashboard" in response.headers["Location"]


def test_dashboard_page_shows_kg_metrics(client):
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert b"College Mess Operations Dashboard (kg)" in response.data
    assert b"Total Food Waste" in response.data
    assert b"Avg Waste per Meal" in response.data
    assert b"consumptionChart" in response.data


def test_entry_page_get_and_post_decimals_and_snacks(client):
    res_get = client.get("/entry")
    assert res_get.status_code == 200
    assert b"Record Daily Mess Weights (kg)" in res_get.data
    assert b"Snacks" in res_get.data

    # POST valid decimal kg record for Snacks
    post_data = {
        "record_date": "2026-11-15",
        "meal_type": "Snacks",
        "menu_name": "Samosa & Mint Chutney",
        "food_prepared_kg": "5.5",
        "food_served_kg": "4.9",
        "food_waste_kg": "0.75",
        "notes": "Test decimal kg entry",
    }
    res_post = client.post("/entry", data=post_data, follow_redirects=True)
    assert res_post.status_code == 200
    assert b"recorded successfully" in res_post.data

    saved = MessRecord.query.filter_by(notes="Test decimal kg entry").first()
    assert saved is not None
    assert saved.meal_type == "Snacks"
    assert saved.food_prepared_kg == 5.5
    assert saved.food_served_kg == 4.9
    assert saved.food_waste_kg == 0.75
    assert saved.resident_students == 35


def test_entry_optional_served_kg_and_negative_validation(client):
    # Leaving food_served_kg blank must succeed
    valid_no_served = {
        "record_date": "2026-11-16",
        "meal_type": "Breakfast",
        "menu_name": "Idli, Vada & Sambar",
        "food_prepared_kg": "12.25",
        "food_served_kg": "",
        "food_waste_kg": "1.25",
        "notes": "No served kg logged",
    }
    res = client.post("/entry", data=valid_no_served, follow_redirects=True)
    assert res.status_code == 200
    saved = MessRecord.query.filter_by(notes="No served kg logged").first()
    assert saved is not None
    assert saved.food_served_kg is None
    assert saved.food_waste_kg == 1.25

    # Negative waste weight must be rejected
    neg_waste = {
        "record_date": "2026-11-17",
        "meal_type": "Dinner",
        "menu_name": "Dal Tadka",
        "food_prepared_kg": "15.0",
        "food_waste_kg": "-0.75",
    }
    res_neg = client.post("/entry", data=neg_waste)
    assert res_neg.status_code == 200
    assert b"cannot be negative" in res_neg.data

    # Waste > Prepared must be rejected
    over_waste = {
        "record_date": "2026-11-17",
        "meal_type": "Dinner",
        "menu_name": "Dal Tadka",
        "food_prepared_kg": "10.0",
        "food_waste_kg": "12.5",
    }
    res_over = client.post("/entry", data=over_waste)
    assert res_over.status_code == 200
    assert b"cannot exceed food prepared (kg)" in res_over.data


def test_edit_record_get_and_post(client):
    rec = MessRecord.query.first()
    assert rec is not None

    res_get = client.get(f"/records/edit/{rec.id}")
    assert res_get.status_code == 200
    assert f"Edit Mess Record #{rec.id}".encode() in res_get.data

    updated_data = {
        "record_date": rec.record_date.strftime("%Y-%m-%d"),
        "meal_type": "Dinner",
        "menu_name": "Updated Paneer Menu",
        "food_prepared_kg": "18.0",
        "food_served_kg": "15.5",
        "food_waste_kg": "2.50",
        "notes": "Updated by kg test",
    }
    res_post = client.post(f"/records/edit/{rec.id}", data=updated_data, follow_redirects=True)
    assert res_post.status_code == 200
    assert f"Record #{rec.id} updated successfully!".encode() in res_post.data

    updated_rec = db.session.get(MessRecord, rec.id)
    assert updated_rec.menu_name == "Updated Paneer Menu"
    assert updated_rec.food_waste_kg == 2.5
    assert updated_rec.waste_percentage == round((2.5 / 18.0) * 100, 2)


def test_delete_record(client):
    rec = MessRecord.query.first()
    rec_id = rec.id
    res = client.post(f"/records/delete/{rec_id}", follow_redirects=True)
    assert res.status_code == 200
    assert b"successfully deleted" in res.data
    assert db.session.get(MessRecord, rec_id) is None


def test_predict_page_redirects_to_dashboard(client):
    res_get = client.get("/predict")
    assert res_get.status_code == 302
    assert "/dashboard" in res_get.headers["Location"]


def test_analytics_page(client):
    res = client.get("/analytics")
    assert res.status_code == 200
    assert b"Weight-Based Food Waste Analytics (kg)" in res.data
    assert b"menuWasteChart" in res.data


def test_records_page_and_filtering_including_snacks(client):
    # Add a Snacks record to verify session filter
    snack = MessRecord(
        record_date=date(2026, 11, 15),
        day_of_week="Sunday",
        meal_type="Snacks",
        menu_name="Bread Pakoda & Tea",
        resident_students=35,
        food_prepared_kg=6.0,
        food_served_kg=5.2,
        food_waste_kg=0.8,
        waste_percentage=13.33,
    )
    db.session.add(snack)
    db.session.commit()

    res = client.get("/records")
    assert res.status_code == 200
    assert b"Previous Mess Weight Logs" in res.data

    res_snack = client.get("/records?meal_type=Snacks")
    assert res_snack.status_code == 200
    assert b"Bread Pakoda" in res_snack.data
    assert b"Rajma Masala" not in res_snack.data

    res_search = client.get("/records?q=Pakoda")
    assert res_search.status_code == 200
    assert b"Bread Pakoda" in res_search.data


def test_surplus_page_and_update(client):
    res = client.get("/surplus")
    assert res.status_code == 200
    assert b"Surplus Food Advisory" in res.data
    assert b"2.75 kg" in res.data
    assert b"Robin Hood Army" in res.data

    adv = SurplusAdvisory.query.first()
    res_post = client.post("/surplus/update", data={
        "advisory_id": str(adv.id),
        "status": "Safe for Donation",
        "verified_by": "Test Supervisor",
        "recipient_organization": "Robin Hood Army",
    }, follow_redirects=True)
    assert res_post.status_code == 200
    assert b"Safe for Donation" in res_post.data


def test_api_chart_data_and_analytics_charts(client):
    res = client.get("/api/chart-data")
    assert res.status_code == 200
    data = res.get_json()
    assert "dates" in data
    assert "prepared_kg" in data
    assert "waste_kg" in data

    res_an = client.get("/api/analytics-charts")
    assert res_an.status_code == 200
    an_data = res_an.get_json()
    assert "avg_wastes_kg" in an_data["menu_analysis"]
    assert "values_kg" in an_data["meal_distribution"]
    assert "waste_kg" in an_data["trend"]


def test_api_export_csv_kg_columns(client):
    res = client.get("/api/export-csv")
    assert res.status_code == 200
    assert "text/csv" in res.headers["Content-Type"]
    assert b"Food Prepared (kg),Food Served (kg),Actual Food Waste (kg)" in res.data


def test_api_health_endpoint_clean_no_error(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.get_json()
    assert data["status"] in ("healthy", "degraded")
    assert data["measurement_unit"] == "kg"
    assert data["error"] is None
    assert data["records"]["mess_records"] > 0


def test_mysql_failover_governance():
    class FakeMySQLStrictConfig:
        SECRET_KEY = "test"
        FLASK_ENV = "development"
        DEBUG = True
        IS_PRODUCTION = False
        ALLOW_SQLITE_FALLBACK = False
        SQLALCHEMY_DATABASE_URI = "mysql+pymysql://invalid_user:invalid_pass@127.0.0.1:3306/invalid_db"
        ACTIVE_DB_TYPE = "mysql"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "connect_args": {"connect_timeout": 1}}

    with pytest.raises(RuntimeError):
        create_app(FakeMySQLStrictConfig)

    class FakeMySQLControlledFallbackConfig(FakeMySQLStrictConfig):
        ALLOW_SQLITE_FALLBACK = True

    fallback_app = create_app(FakeMySQLControlledFallbackConfig)
    assert fallback_app.config["ACTIVE_DB_TYPE"] == "sqlite"
    assert fallback_app.config["DB_FALLBACK_ACTIVE"] is True


def test_records_persist_across_app_restart():
    test_db_file = BASE_DIR / "database" / "test_restart_persistence.db"
    test_db_file.parent.mkdir(parents=True, exist_ok=True)
    if test_db_file.exists():
        test_db_file.unlink()

    class PersistentTestConfig:
        SECRET_KEY = "test-persistent"
        FLASK_ENV = "development"
        DEBUG = False
        TESTING = True
        IS_PRODUCTION = False
        ALLOW_SQLITE_FALLBACK = True
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{test_db_file.as_posix()}"
        ACTIVE_DB_TYPE = "sqlite"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    app1 = create_app(PersistentTestConfig)
    with app1.app_context():
        rec = MessRecord(
            record_date=date(2026, 11, 20),
            day_of_week="Friday",
            meal_type="Dinner",
            menu_name="Dal Tadka & Rice",
            resident_students=35,
            food_prepared_kg=15.5,
            food_served_kg=14.0,
            food_waste_kg=1.85,
            waste_percentage=11.94,
            notes="Persistence verification record",
        )
        db.session.add(rec)
        db.session.commit()
        count1 = MessRecord.query.count()

    app2 = create_app(PersistentTestConfig)
    with app2.app_context():
        count2 = MessRecord.query.count()
        persisted_rec = MessRecord.query.filter_by(notes="Persistence verification record").first()
        assert persisted_rec is not None
        assert persisted_rec.food_waste_kg == 1.85

    assert count1 == count2
    if test_db_file.exists():
        try:
            test_db_file.unlink()
        except Exception:
            pass


def test_ongoing_and_completed_kg_workflow(client):
    # 1. Ongoing entry without measured leftover waste yet
    res_save = client.post("/entry", data={
        "record_date": "2026-11-26",
        "meal_type": "Dinner",
        "menu_name": "Dal Makhani & Roti",
        "food_prepared_kg": "16.0",
        "food_served_kg": "",
        "food_waste_kg": "",
        "notes": "Ongoing kg dining test",
    }, follow_redirects=True)
    assert res_save.status_code == 200
    assert b"saved as Ongoing" in res_save.data

    rec = MessRecord.query.filter_by(notes="Ongoing kg dining test").first()
    assert rec is not None
    assert rec.food_waste_kg is None
    assert rec.waste_percentage is None

    # 2. Dining finishes: operator weighs 3.2 kg leftover (>= 2.5 kg flags SurplusAdvisory)
    res_edit = client.post(f"/records/edit/{rec.id}", data={
        "record_date": "2026-11-26",
        "meal_type": "Dinner",
        "menu_name": "Dal Makhani & Roti",
        "food_prepared_kg": "16.0",
        "food_served_kg": "14.2",
        "food_waste_kg": "3.2",
        "notes": "Completed kg dining test",
    }, follow_redirects=True)
    assert res_edit.status_code == 200

    updated = db.session.get(MessRecord, rec.id)
    assert updated.food_waste_kg == 3.2
    assert updated.waste_percentage == 20.0
    adv = SurplusAdvisory.query.filter_by(record_id=rec.id).first()
    assert adv is not None
    assert adv.surplus_kg == 3.2


def test_csrf_token_enforcement():
    class CSRFActiveConfig(TestRoutesConfig):
        TESTING = True
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CSRFActiveConfig)
    csrf_app.config["TESTING"] = True
    csrf_app.config["WTF_CSRF_ENABLED"] = True

    with csrf_app.test_client() as csrf_client:
        blocked = csrf_client.post("/entry", data={
            "record_date": "2026-11-28",
            "meal_type": "Lunch",
            "menu_name": "Veg Pulao",
            "food_prepared_kg": "15.0",
        })
        assert blocked.status_code == 403

        with csrf_client.session_transaction() as sess:
            sess["_csrf_token"] = "valid-test-csrf-token-xyz"

        allowed = csrf_client.post("/entry", data={
            "csrf_token": "valid-test-csrf-token-xyz",
            "record_date": "2026-11-28",
            "meal_type": "Lunch",
            "menu_name": "Veg Pulao",
            "food_prepared_kg": "15.0",
            "food_waste_kg": "1.5",
        }, follow_redirects=True)
        assert allowed.status_code == 200
        assert b"recorded successfully" in allowed.data


def test_duplicate_entry_redirects_to_edit(client):
    res = client.post("/entry", data={
        "record_date": "2026-11-14",
        "meal_type": "Lunch",
        "menu_name": "Rajma Masala & Steamed Rice",
        "food_prepared_kg": "18.0",
    }, follow_redirects=True)
    assert res.status_code == 200
    assert b"Duplicate Notice" in res.data
    assert b"Redirected to edit page" in res.data


def test_records_pagination_controls(client):
    for i in range(1, 26):
        r = MessRecord(
            record_date=date(2026, 10, i),
            day_of_week="Monday",
            meal_type="Lunch" if i % 2 == 0 else "Snacks",
            menu_name=f"Paginated Menu {i}",
            resident_students=35,
            food_prepared_kg=12.0,
            food_served_kg=10.5,
            food_waste_kg=1.5,
            waste_percentage=12.5,
        )
        db.session.add(r)
    db.session.commit()

    p1 = client.get("/records?page=1")
    assert p1.status_code == 200
    assert b"Page <strong>1</strong> of <strong>2</strong>" in p1.data
    assert b"Next" in p1.data

    p2 = client.get("/records?page=2")
    assert p2.status_code == 200
    assert b"Page <strong>2</strong> of <strong>2</strong>" in p2.data
    assert b"Previous" in p2.data


def test_custom_error_handlers_and_health_path_masking(client):
    res_404 = client.get("/non-existent-audit-endpoint-404")
    assert res_404.status_code == 404
    assert b"Page Not Found" in res_404.data
    assert b"Traceback (most recent call last)" not in res_404.data

    res = client.get("/api/health")
    uri = res.get_json()["database"]["masked_target"]
    assert "Users" not in uri
    assert "LOQ" not in uri
    assert "Desktop" not in uri
