"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: app/routes/api_routes.py
Description: JSON API endpoints for Chart.js (kg), CSV exports (kg),
Impact settings, and System Health monitoring.
=============================================================================
"""

import csv
import io
from datetime import datetime
from flask import Blueprint, jsonify, request, Response, current_app
from sqlalchemy import func, text

from app.config import Config
from app.extensions import db
from app.models.mess_record import MessRecord, SurplusAdvisory, VALID_MEAL_SESSIONS
from app.services.impact_tracker import ImpactTracker

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health")
@api_bp.route("/status")
def health_check():
    """Diagnostic health check verifying application and database connectivity."""
    active_type = current_app.config.get("ACTIVE_DB_TYPE", "sqlite")
    is_fallback = current_app.config.get("DB_FALLBACK_ACTIVE", False)
    uri = current_app.config.get("SQLALCHEMY_DATABASE_URI", "")
    masked_target = Config.get_masked_uri(uri)
    is_prod = current_app.config.get("IS_PRODUCTION", False)
    allow_fallback = current_app.config.get("ALLOW_SQLITE_FALLBACK", False)

    connected = False
    error_msg = None
    try:
        with db.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        connected = True
    except Exception as e:
        error_msg = str(e)

    record_count = 0
    advisory_count = 0
    if connected:
        try:
            record_count = MessRecord.query.count()
            advisory_count = SurplusAdvisory.query.count()
        except Exception as e:
            error_msg = f"Table query error: {str(e)}"

    if not connected:
        overall_status = "unhealthy"
        status_code = 503
    elif is_fallback:
        overall_status = "degraded"
        status_code = 200
    else:
        overall_status = "healthy"
        status_code = 200

    return jsonify({
        "status": overall_status,
        "measurement_unit": "kg",
        "database": {
            "active_type": active_type,
            "connected": connected,
            "masked_target": masked_target,
            "fallback_active": is_fallback,
            "allow_fallback_configured": allow_fallback,
        },
        "records": {
            "mess_records": record_count,
            "surplus_advisories": advisory_count,
        },
        "environment": "production" if is_prod else "development",
        "error": error_msg,
    }), status_code


@api_bp.route("/chart-data")
def chart_data():
    """Returns recent completed records in kilograms (kg) for dashboard Chart.js graphs."""
    records = (
        MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
        .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(16)
        .all()
    )
    records = list(reversed(records))

    dates = [f"{r.record_date.strftime('%d %b')} ({r.meal_type[:1]})" for r in records]
    prepared_kg = [round(float(r.food_prepared_kg), 2) for r in records]
    served_kg = [round(float(r.food_served_kg), 2) if r.food_served_kg is not None else None for r in records]
    waste_kg = [round(float(r.food_waste_kg), 2) for r in records]
    waste_percentages = [r.waste_percentage for r in records]

    return jsonify({
        "dates": dates,
        "prepared_kg": prepared_kg,
        "served_kg": served_kg,
        "waste_kg": waste_kg,
        "waste_percentages": waste_percentages,
    })


@api_bp.route("/analytics-charts")
def analytics_charts():
    """Returns aggregated weight-based (kg) chart data for Analytics page."""
    start_date_str = request.args.get("start_date", "").strip() or None
    end_date_str = request.args.get("end_date", "").strip() or None

    start_dt = None
    end_dt = None
    if start_date_str:
        try:
            start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
        except ValueError:
            pass
    if end_date_str:
        try:
            end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
        except ValueError:
            pass

    # 1. Menu-wise average waste in kg (Top 8 menus)
    menu_q = (
        db.session.query(
            MessRecord.menu_name,
            func.avg(MessRecord.food_waste_kg).label("avg_waste_kg"),
            func.count(MessRecord.id).label("occurrences"),
        )
        .filter(MessRecord.food_waste_kg.isnot(None))
    )
    if start_dt:
        menu_q = menu_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        menu_q = menu_q.filter(MessRecord.record_date <= end_dt)

    menu_stats = (
        menu_q
        .group_by(MessRecord.menu_name)
        .order_by(func.avg(MessRecord.food_waste_kg).desc())
        .limit(8)
        .all()
    )

    menus = [m[0][:24] + ("..." if len(m[0]) > 24 else "") for m in menu_stats]
    avg_wastes_kg = [round(float(m[1]), 2) for m in menu_stats]

    # 2. Total waste in kg by meal session (Breakfast, Lunch, Snacks, Dinner)
    session_q = (
        db.session.query(
            MessRecord.meal_type,
            func.sum(MessRecord.food_waste_kg).label("session_waste_kg"),
        )
        .filter(MessRecord.food_waste_kg.isnot(None))
    )
    if start_dt:
        session_q = session_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        session_q = session_q.filter(MessRecord.record_date <= end_dt)

    session_map = {s[0]: round(float(s[1] or 0.0), 2) for s in session_q.group_by(MessRecord.meal_type).all()}
    session_labels = [s for s in VALID_MEAL_SESSIONS if s in session_map]
    session_values_kg = [session_map[s] for s in session_labels]

    # 3. Historical food waste trend in kg (up to 32 recent sessions)
    trend_q = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
    if start_dt:
        trend_q = trend_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        trend_q = trend_q.filter(MessRecord.record_date <= end_dt)

    recent_records = (
        trend_q
        .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(32)
        .all()
    )
    recent_records = list(reversed(recent_records))
    trend_dates = [f"{r.record_date.strftime('%d %b')} ({r.meal_type[:1]})" for r in recent_records]
    trend_waste_kg = [round(float(r.food_waste_kg), 2) for r in recent_records]

    return jsonify({
        "menu_analysis": {
            "menus": menus,
            "avg_wastes_kg": avg_wastes_kg,
        },
        "meal_distribution": {
            "labels": session_labels,
            "values_kg": session_values_kg,
        },
        "trend": {
            "dates": trend_dates,
            "waste_kg": trend_waste_kg,
        },
    })


@api_bp.route("/export-csv")
def export_csv():
    """Exports all weight-based (kg) mess records as a downloadable CSV report."""
    records = MessRecord.query.order_by(MessRecord.record_date.asc(), MessRecord.id.asc()).all()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Record ID",
        "Date",
        "Day of Week",
        "Meal Session",
        "Menu Name",
        "Hostel Residents",
        "Food Prepared (kg)",
        "Food Served (kg)",
        "Actual Food Waste (kg)",
        "Waste Percentage (%)",
        "Notes",
    ])

    for r in records:
        writer.writerow([
            r.id,
            r.record_date.strftime("%Y-%m-%d"),
            r.day_of_week,
            r.meal_type,
            r.menu_name,
            r.resident_students,
            f"{r.food_prepared_kg:.2f}",
            f"{r.food_served_kg:.2f}" if r.food_served_kg is not None else "Not Logged",
            f"{r.food_waste_kg:.2f}" if r.food_waste_kg is not None else "Pending",
            f"{r.waste_percentage}%" if r.waste_percentage is not None else "Pending",
            r.notes or "",
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mess_food_waste_report.csv"},
    )


@api_bp.route("/impact/summary")
def impact_summary():
    """Returns calculated weight-based (kg) Food Waste Reduction summary metrics."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    try:
        summary_data = ImpactTracker.calculate_summary(start_date_str=start_date, end_date_str=end_date)
        return jsonify({"status": "success", "data": summary_data})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@api_bp.route("/impact/charts")
def impact_charts():
    """Returns Chart.js dataset objects for weight-based (kg) Impact Visualizations."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    try:
        charts_data = ImpactTracker.get_charts_data(start_date_str=start_date, end_date_str=end_date)
        return jsonify({"status": "success", "charts": charts_data})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@api_bp.route("/impact/insights")
def impact_insights():
    """Returns weight-based food waste insights discovered from database records."""
    try:
        insights_data = ImpactTracker.get_insights()
        return jsonify({"status": "success", "insights": insights_data})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@api_bp.route("/impact/settings", methods=["GET", "POST"])
def impact_settings():
    """Retrieves or updates baseline and cost configuration settings."""
    if request.method == "POST":
        data = request.get_json(silent=True) or request.form.to_dict()
        try:
            updated = ImpactTracker.update_settings(data)
            return jsonify({
                "status": "success",
                "message": "Settings updated successfully",
                "settings": updated,
            })
        except Exception as e:
            return jsonify({"status": "error", "message": str(e)}), 400

    settings = ImpactTracker.get_settings()
    return jsonify({"status": "success", "settings": settings})


@api_bp.route("/export-impact-report")
def export_impact_csv():
    """Exports comprehensive weight-based (kg) food waste reduction and impact audit report as CSV."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    summary = ImpactTracker.calculate_summary(start_date_str=start_date, end_date_str=end_date)
    charts = ImpactTracker.get_charts_data(start_date_str=start_date, end_date_str=end_date)
    insights = ImpactTracker.get_insights()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["MESSMIND - WEIGHT-BASED (KG) FOOD WASTE AUDIT REPORT"])
    writer.writerow(["Generated On", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow(["Hostel Mess Scope", f"{summary['resident_students']} Resident Students | Direct Weighing (kg)"])
    writer.writerow([])

    writer.writerow(["EXECUTIVE IMPACT SUMMARY"])
    writer.writerow(["Metric", "Value", "Notes"])
    writer.writerow(["Food Waste Reduction", f"{summary['reduction_percentage']}%", "Weighted change from baseline waste rate"])
    writer.writerow(["Total Food Saved", f"{summary['total_food_saved_kg']} kg", "Measured reduction relative to baseline waste rate"])
    writer.writerow(["Total Waste Generated (Current)", f"{summary['total_waste_generated_kg']} kg", "Actual weighed leftover food in kg"])
    writer.writerow(["Average Waste per Meal", f"{summary['avg_waste_per_meal_kg']} kg", "Average measured leftover waste per logged meal session"])
    writer.writerow(["Estimated Money Saved", f"INR {summary['total_money_saved']:,.2f}", f"Based on INR {summary['cost_per_kg']:.2f} per kg"])
    writer.writerow(["Daily Food Waste Reduction", f"{summary['daily_reduction_kg']} kg/day", ""])
    writer.writerow(["Weekly Food Waste Reduction", f"{summary['weekly_reduction_kg']} kg/week", ""])
    writer.writerow(["Monthly Food Waste Reduction", f"{summary['monthly_reduction_kg']} kg/month", ""])
    writer.writerow(["Annual Projected Savings", f"INR {summary['annual_projected_savings']:,.2f}", ""])
    writer.writerow([])

    writer.writerow(["ENVIRONMENTAL IMPACT METRICS (MODEL ESTIMATES)"])
    writer.writerow(["Metric", "Estimated Value", "Standard Factor Reference"])
    writer.writerow(["Estimated GHG Emissions Avoided", f"{summary['co2_prevented_kg']} kg CO2e", f"{summary['co2_factor']} kg CO2e per kg food waste (FAO/EPA WARM)"])
    writer.writerow(["Estimated Water Conserved", f"{summary['water_conserved_liters']:,.0f} Liters", f"{summary['water_factor']:.0f} L water per kg food"])
    writer.writerow(["Estimated Landfill Diversion", f"{summary['landfill_diverted_kg']} kg", "Diverted from municipal disposal"])
    writer.writerow([])

    writer.writerow(["BASELINE VS TRACKING PERIOD COMPARISON"])
    writer.writerow(["Parameter", "Baseline Period (Manual)", "Current Period"])
    b = summary["baseline"]
    c = summary["current"]
    writer.writerow(["Record Count", b["record_count"], c["record_count"]])
    writer.writerow(["Tracked Operating Days", b["unique_days"], c["unique_days"]])
    writer.writerow(["Food Prepared (kg)", f"{b['prepared_kg']} kg", f"{c['prepared_kg']} kg"])
    writer.writerow(["Food Served (kg)", f"{b['served_kg']} kg", f"{c['served_kg']} kg"])
    writer.writerow(["Actual Leftover Waste (kg)", f"{b['waste_kg']} kg", f"{c['waste_kg']} kg"])
    writer.writerow(["Average Waste per Meal (kg)", f"{b['avg_waste_per_meal_kg']} kg", f"{c['avg_waste_per_meal_kg']} kg"])
    writer.writerow(["Waste Percentage", f"{b['waste_percentage']}%", f"{c['waste_percentage']}%"])
    writer.writerow(["Daily Average Waste (kg)", f"{b['daily_avg_waste_kg']} kg/day", f"{c['daily_avg_waste_kg']} kg/day"])
    writer.writerow([])

    writer.writerow(["WEEKLY WASTE REDUCTION PROGRESSION"])
    writer.writerow(["Calendar Week", "Actual Waste (kg)", "Expected Baseline Waste (kg)", "Food Saved (kg)", "Reduction (%)"])
    wk = charts["weekly_reduction"]
    for i in range(len(wk["labels"])):
        writer.writerow([
            wk["labels"][i],
            f"{wk['actual_waste_kg'][i]} kg",
            f"{wk['baseline_waste_kg'][i]} kg",
            f"{wk['food_saved_kg'][i]} kg",
            f"{wk['reduction_percentages'][i]}%",
        ])
    writer.writerow([])

    writer.writerow(["MENU-WISE WASTE AUDIT (KG)"])
    writer.writerow(["Menu Item", "Total Waste (kg)", "Average Waste / Session (kg)", "Average Waste Rate (%)", "Session Count"])
    for m in insights["top_wasted_menus"]:
        writer.writerow([
            m["menu_name"],
            f"{m['total_waste_kg']} kg",
            f"{m['avg_waste_kg']} kg",
            f"{m['avg_waste_pct']}%",
            m["occurrences"],
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mess_food_waste_impact_audit.csv"},
    )
