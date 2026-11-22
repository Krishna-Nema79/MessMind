"""
=============================================================================
AI-POWERED FOOD WASTE PREDICTION SYSTEM
Module: app/routes/api_routes.py
Description: JSON API endpoints for Chart.js, CSV reporting, and System Health/Diagnostic monitoring.
=============================================================================
"""

import csv
import io
from datetime import datetime
from flask import Blueprint, jsonify, request, Response, current_app
from sqlalchemy import func, text

from app.config import Config
from app.extensions import db
from app.models.mess_record import MessRecord, PredictionLog, SurplusAdvisory, SystemSetting
from ml_engine.predict import get_predictor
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

    # Live database connection ping
    connected = False
    error_msg = None
    try:
        with db.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        connected = True
    except Exception as e:
        error_msg = str(e)

    # Query record counts if connected
    record_count = 0
    prediction_count = 0
    advisory_count = 0
    if connected:
        try:
            record_count = MessRecord.query.count()
            prediction_count = PredictionLog.query.count()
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
        "database": {
            "active_type": active_type,
            "connected": connected,
            "masked_target": masked_target,
            "fallback_active": is_fallback,
            "allow_fallback_configured": allow_fallback,
        },
        "records": {
            "mess_records": record_count,
            "prediction_logs": prediction_count,
            "surplus_advisories": advisory_count,
        },
        "environment": "production" if is_prod else "development",
        "error": error_msg,
    }), status_code


@api_bp.route("/chart-data")
def chart_data():
    """
    Returns recent completed records for dashboard Chart.js graphs.
    Filters out in-progress meals where actual consumption has not occurred yet.
    """
    records = (
        MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))
        .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(14)
        .all()
    )
    # Reverse to chronological order for line/bar visualization
    records = list(reversed(records))

    dates = [f"{r.record_date.strftime('%d %b')} ({r.meal_type[:1]})" for r in records]
    prepared = [r.prepared_meals for r in records]
    consumed = [r.consumed_meals for r in records]
    wasted = [r.wasted_meals for r in records]
    waste_percentages = [r.waste_percentage for r in records]

    return jsonify({
        "dates": dates,
        "prepared": prepared,
        "consumed": consumed,
        "wasted": wasted,
        "waste_percentages": waste_percentages,
    })


@api_bp.route("/analytics-charts")
def analytics_charts():
    """
    Returns aggregated data for analytics visualizations based on verified completed meals.
    Supports optional date filtering via start_date and end_date query parameters.
    """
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

    # 1. Menu-wise average waste ranking (Top 8 menus)
    menu_q = (
        db.session.query(
            MessRecord.menu_name,
            func.avg(MessRecord.wasted_meals).label("avg_waste"),
            func.count(MessRecord.id).label("occurrences")
        )
        .filter(MessRecord.wasted_meals.isnot(None))
    )
    if start_dt:
        menu_q = menu_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        menu_q = menu_q.filter(MessRecord.record_date <= end_dt)

    menu_stats = (
        menu_q
        .group_by(MessRecord.menu_name)
        .order_by(func.avg(MessRecord.wasted_meals).desc())
        .limit(8)
        .all()
    )

    menus = [m[0][:24] + ("..." if len(m[0]) > 24 else "") for m in menu_stats]
    avg_wastes = [round(float(m[1]), 1) for m in menu_stats]

    # 2. Waste by meal session (Breakfast vs Lunch vs Dinner)
    session_q = (
        db.session.query(
            MessRecord.meal_type,
            func.sum(MessRecord.wasted_meals).label("session_waste")
        )
        .filter(MessRecord.wasted_meals.isnot(None))
    )
    if start_dt:
        session_q = session_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        session_q = session_q.filter(MessRecord.record_date <= end_dt)

    session_stats = (
        session_q
        .group_by(MessRecord.meal_type)
        .all()
    )

    session_labels = [s[0] for s in session_stats]
    session_values = [int(s[1] or 0) for s in session_stats]

    # 3. Waste trend records
    trend_q = MessRecord.query.filter(MessRecord.wasted_meals.isnot(None))
    if start_dt:
        trend_q = trend_q.filter(MessRecord.record_date >= start_dt)
    if end_dt:
        trend_q = trend_q.filter(MessRecord.record_date <= end_dt)

    recent_records = (
        trend_q
        .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(30)
        .all()
    )
    recent_records = list(reversed(recent_records))
    trend_dates = [f"{r.record_date.strftime('%d %b')}" for r in recent_records]
    trend_wastes = [r.wasted_meals for r in recent_records]

    return jsonify({
        "menu_analysis": {
            "menus": menus,
            "avg_wastes": avg_wastes,
        },
        "meal_distribution": {
            "labels": session_labels,
            "values": session_values,
        },
        "trend": {
            "dates": trend_dates,
            "wasted_meals": trend_wastes,
        },
    })


@api_bp.route("/predict", methods=["POST"])
def api_predict():
    """JSON API endpoint for programmatic prediction."""
    data = request.get_json(silent=True) or request.form
    date_str = data.get("date")
    meal_type = data.get("meal_type")
    menu_name = data.get("menu_name")
    attendance = data.get("attendance")

    if not all([date_str, meal_type, menu_name, attendance]):
        return jsonify({"error": "Missing required fields: date, meal_type, menu_name, attendance"}), 400

    try:
        predictor = get_predictor()
        res = predictor.predict(
            date_str=date_str,
            meal_type=meal_type,
            menu_name=menu_name,
            attendance=int(attendance),
        )
        return jsonify(res)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@api_bp.route("/export-csv")
def export_csv():
    """Exports all mess records as a downloadable CSV report including workflow metrics."""
    records = MessRecord.query.order_by(MessRecord.record_date.asc(), MessRecord.id.asc()).all()

    output = io.StringIO()
    writer = csv.writer(output)

    # Header Row
    writer.writerow([
        "Record ID",
        "Date",
        "Day of Week",
        "Meal Session",
        "Menu Name",
        "Hostel Attendance",
        "Prepared Meals",
        "Consumed Meals",
        "Actual Wasted Meals",
        "Waste Percentage (%)",
        "AI Predicted Demand",
        "Estimated Surplus Before Prep",
        "Prediction Error",
        "Notes",
    ])

    for r in records:
        writer.writerow([
            r.id,
            r.record_date.strftime("%Y-%m-%d"),
            r.day_of_week,
            r.meal_type,
            r.menu_name,
            r.attendance,
            r.prepared_meals,
            r.consumed_meals if r.consumed_meals is not None else "Pending",
            r.wasted_meals if r.wasted_meals is not None else "Pending",
            f"{r.waste_percentage}%" if r.waste_percentage is not None else "Pending",
            r.predicted_meals if r.predicted_meals is not None else "N/A",
            f"{r.estimated_surplus:+d}" if r.estimated_surplus is not None else "N/A",
            f"{r.prediction_error:+d}" if r.prediction_error is not None else "N/A",
            r.notes or "",
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mess_food_waste_report.csv"},
    )


# =============================================================================
# FOOD WASTE REDUCTION & IMPACT API ENDPOINTS
# =============================================================================

@api_bp.route("/impact/summary")
def impact_summary():
    """Returns calculated Food Waste Reduction summary metrics, baseline comparisons, and savings."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None

    try:
        summary_data = ImpactTracker.calculate_summary(start_date_str=start_date, end_date_str=end_date)
        return jsonify({
            "status": "success",
            "data": summary_data
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@api_bp.route("/impact/charts")
def impact_charts():
    """Returns Chart.js dataset objects for Impact Visualizations."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    try:
        charts_data = ImpactTracker.get_charts_data(start_date_str=start_date, end_date_str=end_date)
        return jsonify({
            "status": "success",
            "charts": charts_data
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


@api_bp.route("/impact/insights")
def impact_insights():
    """Returns automated food waste insights discovered from database records."""
    try:
        insights_data = ImpactTracker.get_insights()
        return jsonify({
            "status": "success",
            "insights": insights_data
        })
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 500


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
                "settings": updated
            })
        except Exception as e:
            return jsonify({
                "status": "error",
                "message": str(e)
            }), 400

    settings = ImpactTracker.get_settings()
    return jsonify({
        "status": "success",
        "settings": settings
    })


@api_bp.route("/export-impact-report")
def export_impact_csv():
    """Exports comprehensive food waste reduction and impact audit report as CSV."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    summary = ImpactTracker.calculate_summary(start_date_str=start_date, end_date_str=end_date)
    charts = ImpactTracker.get_charts_data(start_date_str=start_date, end_date_str=end_date)
    insights = ImpactTracker.get_insights()

    output = io.StringIO()
    writer = csv.writer(output)

    # 1. Executive Summary Block
    writer.writerow(["MESSMIND - FOOD WASTE REDUCTION & IMPACT AUDIT REPORT"])
    writer.writerow(["Generated On", datetime.now().strftime("%Y-%m-%d %H:%M:%S")])
    writer.writerow(["Tagline", "Predict Better. Prepare Smarter. Waste Less."])
    writer.writerow([])

    # 2. Key Performance Indicators
    writer.writerow(["EXECUTIVE IMPACT SUMMARY"])
    writer.writerow(["Metric", "Value", "Unit / Notes"])
    writer.writerow(["Food Waste Reduction", f"{summary['reduction_percentage']}%", "Formula: ((Baseline - Current) / Baseline) * 100"])
    writer.writerow(["Total Food Saved", f"{summary['total_food_saved_kg']} kg", "Portions saved from municipal waste"])
    writer.writerow(["Meals Saved / Better Utilized", summary['meals_saved'], "Equivalent meal plates"])
    writer.writerow(["Total Waste Generated (Current)", f"{summary['total_waste_generated_kg']} kg", "Actual unconsumed food"])
    writer.writerow(["Estimated Money Saved", f"INR {summary['total_money_saved']:,.2f}", f"Based on INR {summary['cost_per_kg']:.2f} per kg"])
    writer.writerow(["Daily Food Waste Reduction", f"{summary['daily_reduction_kg']} kg/day", f"{summary['daily_reduction_meals']} meals/day"])
    writer.writerow(["Weekly Food Waste Reduction", f"{summary['weekly_reduction_kg']} kg/week", f"{summary['weekly_reduction_meals']} meals/week"])
    writer.writerow(["Monthly Food Waste Reduction", f"{summary['monthly_reduction_kg']} kg/month", f"{summary['monthly_reduction_meals']} meals/month"])
    writer.writerow(["Annual Projected Savings", f"INR {summary['annual_projected_savings']:,.2f}", "Projected annualized monetary savings"])
    writer.writerow([])

    # 3. Environmental Impact Block
    writer.writerow(["ENVIRONMENTAL IMPACT METRICS"])
    writer.writerow(["Metric", "Value", "Standard Factor Reference"])
    writer.writerow(["GHG Emissions Prevented", f"{summary['co2_prevented_kg']} kg CO2e", f"{summary['co2_factor']} kg CO2e per kg food waste (FAO/EPA)"])
    writer.writerow(["Water Conserved", f"{summary['water_conserved_liters']:,.0f} Liters", f"{summary['water_factor']:.0f} L embedded water per kg food"])
    writer.writerow(["Landfill Solid Waste Diverted", f"{summary['landfill_diverted_kg']} kg", "Diverted from municipal disposal"])
    writer.writerow([])

    # 4. Baseline vs Current Comparison
    writer.writerow(["BASELINE VS IMPLEMENTATION PERIOD COMPARISON"])
    writer.writerow(["Parameter", "Baseline Period (Manual)", "Implementation Period (System Active)"])
    b = summary["baseline"]
    c = summary["current"]
    writer.writerow(["Record Count", b["record_count"], c["record_count"]])
    writer.writerow(["Tracked Operating Days", b["unique_days"], c["unique_days"]])
    writer.writerow(["Prepared Meals", b["prepared_meals"], c["prepared_meals"]])
    writer.writerow(["Consumed Meals", b["consumed_meals"], c["consumed_meals"]])
    writer.writerow(["Actual Wasted Meals", b["wasted_meals"], c["wasted_meals"]])
    writer.writerow(["Actual Waste (kg)", f"{b['waste_kg']} kg", f"{c['waste_kg']} kg"])
    writer.writerow(["Waste Percentage", f"{b['waste_percentage']}%", f"{c['waste_percentage']}%"])
    writer.writerow(["Daily Average Waste (kg)", f"{b['daily_avg_waste_kg']} kg/day", f"{c['daily_avg_waste_kg']} kg/day"])
    writer.writerow([])

    # 5. Weekly Waste Reduction Breakdown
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

    # 6. Top Wasted Menus
    writer.writerow(["MENU-WISE WASTE AUDIT"])
    writer.writerow(["Menu Item", "Total Unconsumed Meals", "Average Waste Rate (%)", "Session Count"])
    for m in insights["top_wasted_menus"]:
        writer.writerow([
            m["menu_name"],
            m["total_waste_meals"],
            f"{m['avg_waste_pct']}%",
            m["occurrences"],
        ])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mess_food_waste_impact_audit.csv"},
    )

