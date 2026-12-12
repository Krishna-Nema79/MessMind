"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: app/routes/main_routes.py
Description: Main UI routes for Dashboard, Weight-Based Daily Entry (kg),
Analytics, Impact Audit Report, Records, and Surplus Food Advisory.
=============================================================================
"""

from datetime import datetime, date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy import func

from app.extensions import db
from app.models.mess_record import (
    MessRecord,
    SurplusAdvisory,
    VALID_MEAL_SESSIONS,
    DEFAULT_RESIDENT_STUDENTS,
    SURPLUS_THRESHOLD_KG,
)
from app.services.impact_tracker import ImpactTracker

main_bp = Blueprint("main", __name__)

MAX_MEAL_WEIGHT_KG = 500.0


@main_bp.route("/")
def index():
    """Root route redirects to dashboard."""
    return redirect(url_for("main.dashboard"))


@main_bp.route("/dashboard")
def dashboard():
    """Operations Dashboard displaying weight-based (kg) totals, averages, and trends."""
    total_records = MessRecord.query.count()
    completed_records = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None)).count()
    ongoing_records = MessRecord.query.filter(MessRecord.food_waste_kg.is_(None)).count()

    if total_records > 0:
        total_prepared_kg = round(
            float(db.session.query(func.sum(MessRecord.food_prepared_kg)).scalar() or 0.0), 2
        )
        total_served_kg = round(
            float(
                db.session.query(func.sum(MessRecord.food_served_kg))
                .filter(MessRecord.food_served_kg.isnot(None))
                .scalar()
                or 0.0
            ),
            2,
        )
        total_waste_kg = round(
            float(
                db.session.query(func.sum(MessRecord.food_waste_kg))
                .filter(MessRecord.food_waste_kg.isnot(None))
                .scalar()
                or 0.0
            ),
            2,
        )
        completed_prep_kg = float(
            db.session.query(func.sum(MessRecord.food_prepared_kg))
            .filter(MessRecord.food_waste_kg.isnot(None))
            .scalar()
            or 0.0
        )
        waste_pct = round((total_waste_kg / completed_prep_kg) * 100.0, 2) if completed_prep_kg > 0 else 0.0
        avg_waste_per_meal_kg = round(total_waste_kg / completed_records, 2) if completed_records > 0 else 0.0
    else:
        total_prepared_kg = 0.0
        total_served_kg = 0.0
        total_waste_kg = 0.0
        waste_pct = 0.0
        avg_waste_per_meal_kg = 0.0

    stats = {
        "total_prepared_kg": total_prepared_kg,
        "total_served_kg": total_served_kg,
        "total_waste_kg": total_waste_kg,
        "avg_waste_per_meal_kg": avg_waste_per_meal_kg,
        "waste_percentage": waste_pct,
        "total_records": total_records,
        "completed_records": completed_records,
        "ongoing_records": ongoing_records,
    }

    impact_summary = ImpactTracker.calculate_summary()
    insights = ImpactTracker.get_insights()

    recent_records = (
        MessRecord.query.order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(8)
        .all()
    )

    # Meal-wise operational breakdown across all 4 sessions (Breakfast, Lunch, Snacks, Dinner)
    meal_rows = (
        db.session.query(
            MessRecord.meal_type,
            func.count(MessRecord.id),
            func.sum(MessRecord.food_prepared_kg),
            func.sum(MessRecord.food_served_kg),
            func.sum(MessRecord.food_waste_kg),
        )
        .filter(MessRecord.food_waste_kg.isnot(None))
        .group_by(MessRecord.meal_type)
        .all()
    )
    meal_map = {row[0]: row for row in meal_rows}
    meal_breakdown = []
    for session_name in VALID_MEAL_SESSIONS:
        row = meal_map.get(session_name)
        if row and (row[2] or 0) > 0:
            sessions = int(row[1])
            prep_kg = round(float(row[2] or 0.0), 2)
            served_kg = round(float(row[3] or 0.0), 2)
            waste_kg = round(float(row[4] or 0.0), 2)
            avg_kg = round(waste_kg / sessions, 2) if sessions > 0 else 0.0
            pct = round((waste_kg / prep_kg) * 100.0, 1) if prep_kg > 0 else 0.0
            meal_breakdown.append({
                "meal_type": session_name,
                "sessions": sessions,
                "prepared_kg": prep_kg,
                "served_kg": served_kg,
                "waste_kg": waste_kg,
                "avg_waste_kg": avg_kg,
                "waste_pct": pct,
            })

    # Today's or Latest Service Day snapshot
    today_dt = date.today()
    today_records = (
        MessRecord.query.filter(MessRecord.record_date == today_dt)
        .order_by(MessRecord.id.asc())
        .all()
    )
    is_today_data = len(today_records) > 0
    latest_date = today_dt if is_today_data else db.session.query(func.max(MessRecord.record_date)).scalar()
    if not is_today_data and latest_date:
        today_records = (
            MessRecord.query.filter(MessRecord.record_date == latest_date)
            .order_by(MessRecord.id.asc())
            .all()
        )

    return render_template(
        "dashboard.html",
        stats=stats,
        impact=impact_summary,
        insights=insights,
        recent_records=recent_records,
        meal_breakdown=meal_breakdown,
        today_records=today_records,
        latest_date=latest_date,
        is_today_data=is_today_data,
    )


def _sync_surplus_advisory(record: MessRecord):
    """Creates or updates a SurplusAdvisory if actual food waste reaches the kg threshold."""
    if record.food_waste_kg is not None and record.food_waste_kg >= SURPLUS_THRESHOLD_KG:
        existing_advisory = SurplusAdvisory.query.filter_by(record_id=record.id).first()
        if existing_advisory:
            existing_advisory.surplus_kg = record.food_waste_kg
            existing_advisory.date = record.record_date
            existing_advisory.meal_type = record.meal_type
        else:
            advisory = SurplusAdvisory(
                record_id=record.id,
                date=record.record_date,
                meal_type=record.meal_type,
                surplus_kg=record.food_waste_kg,
                status="Pending Review",
                food_safety_verified=False,
                advisory_notes=(
                    f"Flagged automatically from kitchen log ({record.food_waste_kg:.2f} kg leftover) "
                    f"for {record.menu_name}."
                ),
            )
            db.session.add(advisory)
        return True
    return False


@main_bp.route("/entry", methods=["GET", "POST"])
def entry():
    """Daily Weight-Based Data Entry form handling (kg) with validation and duplicate protection."""
    today_str = date.today().strftime("%Y-%m-%d")

    prefill_date = request.args.get("date", today_str)
    prefill_meal = request.args.get("meal", "Lunch")
    prefill_menu = request.args.get("menu", "")
    prefill_prep = request.args.get("prep", "")
    prefill_served = request.args.get("served", "")
    prefill_waste = request.args.get("waste", "")
    prefill_notes = request.args.get("notes", "")

    if request.method == "POST":
        record_date_raw = request.form.get("record_date", "").strip()
        meal_type = request.form.get("meal_type", "").strip()
        menu_name = request.form.get("menu_name", "").strip()
        prepared_raw = request.form.get("food_prepared_kg", "").strip()
        served_raw = request.form.get("food_served_kg", "").strip()
        waste_raw = request.form.get("food_waste_kg", "").strip()
        notes = request.form.get("notes", "").strip()

        def _rerender_form():
            return render_template(
                "entry.html",
                today_str=record_date_raw or today_str,
                prefill_meal=meal_type or "Lunch",
                prefill_menu=menu_name,
                prefill_prep=prepared_raw,
                prefill_served=served_raw,
                prefill_waste=waste_raw,
                prefill_notes=notes,
                valid_sessions=VALID_MEAL_SESSIONS,
            )

        try:
            # 1. Required fields check
            if not record_date_raw or not meal_type or not menu_name or not prepared_raw:
                flash("Please fill in all required fields (Date, Meal Session, Menu, Food Prepared kg).", "danger")
                return _rerender_form()

            if meal_type not in VALID_MEAL_SESSIONS:
                flash("Validation Error: Please select a valid meal session (Breakfast, Lunch, Snacks, or Dinner).", "danger")
                return _rerender_form()

            # 2. Date parsing validation
            try:
                record_date = datetime.strptime(record_date_raw, "%Y-%m-%d").date()
            except ValueError:
                flash("Validation Error: Invalid date format. Please use YYYY-MM-DD.", "danger")
                return _rerender_form()

            # 3. Weight validation (allow decimals such as 2.5 or 0.75; disallow negatives)
            try:
                food_prepared_kg = round(float(prepared_raw), 2)
            except ValueError:
                flash("Validation Error: Food prepared weight must be a valid number in kg.", "danger")
                return _rerender_form()

            if food_prepared_kg <= 0:
                flash("Validation Error: Food prepared weight must be greater than zero kg.", "danger")
                return _rerender_form()

            if food_prepared_kg > MAX_MEAL_WEIGHT_KG:
                flash(f"Validation Error: Food prepared weight exceeds hostel limit ({MAX_MEAL_WEIGHT_KG:.0f} kg).", "danger")
                return _rerender_form()

            # Optional: Food served (kg)
            if served_raw != "":
                try:
                    food_served_kg = round(float(served_raw), 2)
                except ValueError:
                    flash("Validation Error: Food served weight must be a valid number in kg.", "danger")
                    return _rerender_form()
                if food_served_kg < 0:
                    flash("Validation Error: Food served weight cannot be negative.", "danger")
                    return _rerender_form()
                if food_served_kg > food_prepared_kg:
                    flash("Validation Error: Food served (kg) cannot exceed food prepared (kg).", "danger")
                    return _rerender_form()
            else:
                food_served_kg = None

            # Optional if ongoing, otherwise directly weighed leftover waste (kg)
            if waste_raw != "":
                try:
                    food_waste_kg = round(float(waste_raw), 2)
                except ValueError:
                    flash("Validation Error: Actual leftover waste weight must be a valid number in kg.", "danger")
                    return _rerender_form()
                if food_waste_kg < 0:
                    flash("Validation Error: Food waste weight cannot be negative.", "danger")
                    return _rerender_form()
                if food_waste_kg > food_prepared_kg:
                    flash("Validation Error: Leftover waste (kg) cannot exceed food prepared (kg).", "danger")
                    return _rerender_form()
            else:
                food_waste_kg = None

            # 4. Duplicate check (One record per session per day)
            existing_duplicate = MessRecord.query.filter_by(record_date=record_date, meal_type=meal_type).first()
            if existing_duplicate:
                flash(
                    f"Duplicate Notice: A log for {meal_type} on {record_date} already exists (Record #{existing_duplicate.id}). "
                    "Redirected to edit page to update the existing record.",
                    "warning",
                )
                return redirect(url_for("main.edit_record", record_id=existing_duplicate.id))

            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            day_name = days[record_date.weekday()]

            record = MessRecord(
                record_date=record_date,
                day_of_week=day_name,
                meal_type=meal_type,
                menu_name=menu_name,
                resident_students=DEFAULT_RESIDENT_STUDENTS,
                food_prepared_kg=food_prepared_kg,
                food_served_kg=food_served_kg,
                food_waste_kg=food_waste_kg,
                notes=notes,
            )
            record.calculate_waste()

            db.session.add(record)
            db.session.commit()

            flagged = _sync_surplus_advisory(record)
            if flagged:
                db.session.commit()
                flash(
                    f"Record #{record.id} saved! High leftover waste ({record.food_waste_kg:.2f} kg) flagged for safety review in Surplus Advisory.",
                    "warning",
                )
            elif record.food_waste_kg is None:
                flash(
                    f"Kitchen preparation for {menu_name} ({food_prepared_kg:.2f} kg) saved as Ongoing! Enter actual leftover waste (kg) once dining ends.",
                    "info",
                )
            else:
                flash(
                    f"Mess log for {menu_name} ({meal_type}) recorded successfully! Measured waste: {record.food_waste_kg:.2f} kg ({record.waste_percentage}%).",
                    "success",
                )

            return redirect(url_for("main.dashboard"))

        except Exception as e:
            db.session.rollback()
            flash(f"An error occurred while saving: {str(e)}", "danger")
            return _rerender_form()

    return render_template(
        "entry.html",
        today_str=prefill_date,
        prefill_meal=prefill_meal,
        prefill_menu=prefill_menu,
        prefill_prep=prefill_prep,
        prefill_served=prefill_served,
        prefill_waste=prefill_waste,
        prefill_notes=prefill_notes,
        valid_sessions=VALID_MEAL_SESSIONS,
    )


@main_bp.route("/predict", methods=["GET", "POST"])
def predict():
    """Redirect to dashboard as AI/ML prediction functionality has been retired."""
    flash("The AI demand prediction feature has been retired. MessMind is focused on Daily Meal Logging and Weight-Based (kg) Waste Tracking.", "info")
    return redirect(url_for("main.dashboard"))


@main_bp.route("/analytics")
def analytics():
    """Weight-based Waste Analytics page displaying aggregated kg metrics and impact analysis."""
    start_date_str = request.args.get("start_date", "").strip()
    end_date_str = request.args.get("end_date", "").strip()

    total_records = MessRecord.query.count()
    completed_records = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None)).count()

    if completed_records > 0:
        total_waste_kg = float(
            db.session.query(func.sum(MessRecord.food_waste_kg))
            .filter(MessRecord.food_waste_kg.isnot(None))
            .scalar()
            or 0.0
        )
        unique_days = (
            db.session.query(func.count(func.distinct(MessRecord.record_date)))
            .filter(MessRecord.food_waste_kg.isnot(None))
            .scalar()
            or 1
        )
        daily_avg_waste_kg = round(total_waste_kg / max(1, unique_days), 2)
        avg_waste_per_meal_kg = round(total_waste_kg / completed_records, 2)

        recent_7_dates = (
            db.session.query(MessRecord.record_date)
            .filter(MessRecord.food_waste_kg.isnot(None))
            .distinct()
            .order_by(MessRecord.record_date.desc())
            .limit(7)
            .all()
        )
        date_list = [d[0] for d in recent_7_dates]
        if date_list:
            w_prep = float(
                db.session.query(func.sum(MessRecord.food_prepared_kg))
                .filter(MessRecord.record_date.in_(date_list), MessRecord.food_waste_kg.isnot(None))
                .scalar()
                or 0.0
            )
            w_waste = float(
                db.session.query(func.sum(MessRecord.food_waste_kg))
                .filter(MessRecord.record_date.in_(date_list), MessRecord.food_waste_kg.isnot(None))
                .scalar()
                or 0.0
            )
            weekly_waste_pct = round((w_waste / w_prep) * 100.0, 2) if w_prep > 0 else 0.0
        else:
            weekly_waste_pct = 0.0

        sixty_days_ago = date.today() - timedelta(days=60)
        monthly_total_waste_kg = round(
            float(
                db.session.query(func.sum(MessRecord.food_waste_kg))
                .filter(MessRecord.record_date >= sixty_days_ago, MessRecord.food_waste_kg.isnot(None))
                .scalar()
                or total_waste_kg
            ),
            2,
        )
    else:
        daily_avg_waste_kg = 0.0
        avg_waste_per_meal_kg = 0.0
        weekly_waste_pct = 0.0
        monthly_total_waste_kg = 0.0

    analytics_data = {
        "daily_avg_waste_kg": daily_avg_waste_kg,
        "avg_waste_per_meal_kg": avg_waste_per_meal_kg,
        "weekly_waste_pct": weekly_waste_pct,
        "monthly_total_waste_kg": monthly_total_waste_kg,
        "total_records": total_records,
        "completed_records": completed_records,
    }

    impact_summary = ImpactTracker.calculate_summary(start_date_str=start_date_str, end_date_str=end_date_str)
    insights = ImpactTracker.get_insights()

    return render_template(
        "analytics.html",
        analytics=analytics_data,
        impact=impact_summary,
        insights=insights,
        filter_start=start_date_str,
        filter_end=end_date_str,
    )


@main_bp.route("/impact-report")
def impact_report():
    """Printable executive view of the Weight-Based Food Waste Impact Audit Report."""
    start_date = request.args.get("start_date", "").strip() or None
    end_date = request.args.get("end_date", "").strip() or None
    summary = ImpactTracker.calculate_summary(start_date_str=start_date, end_date_str=end_date)
    charts = ImpactTracker.get_charts_data(start_date_str=start_date, end_date_str=end_date)
    insights = ImpactTracker.get_insights()
    now_str = datetime.now().strftime("%d %B %Y, %I:%M %p")

    return render_template(
        "impact_report.html",
        summary=summary,
        charts=charts,
        insights=insights,
        generated_at=now_str,
    )


@main_bp.route("/records")
def records():
    """Historical records table view with date, meal session (incl. Snacks), menu search, and pagination."""
    page = request.args.get("page", 1, type=int)
    per_page = 20
    start_date_str = request.args.get("start_date", "").strip()
    end_date_str = request.args.get("end_date", "").strip()
    meal_type = request.args.get("meal_type", "").strip()
    search_q = request.args.get("q", "").strip()

    query = MessRecord.query

    if start_date_str:
        try:
            start_dt = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            query = query.filter(MessRecord.record_date >= start_dt)
        except ValueError:
            pass

    if end_date_str:
        try:
            end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            query = query.filter(MessRecord.record_date <= end_dt)
        except ValueError:
            pass

    if meal_type:
        query = query.filter(MessRecord.meal_type == meal_type)

    if search_q:
        query = query.filter(MessRecord.menu_name.ilike(f"%{search_q}%"))

    # Summary stats over currently filtered completed records
    filtered_completed = query.filter(MessRecord.food_waste_kg.isnot(None)).all()
    filtered_waste_kg = round(sum(float(r.food_waste_kg or 0.0) for r in filtered_completed), 2)
    filtered_avg_waste_kg = (
        round(filtered_waste_kg / len(filtered_completed), 2) if filtered_completed else 0.0
    )

    pagination = query.order_by(MessRecord.record_date.desc(), MessRecord.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )

    return render_template(
        "records.html",
        records=pagination.items,
        pagination=pagination,
        filter_start=start_date_str,
        filter_end=end_date_str,
        filter_meal=meal_type,
        search_q=search_q,
        filtered_waste_kg=filtered_waste_kg,
        filtered_avg_waste_kg=filtered_avg_waste_kg,
        valid_sessions=VALID_MEAL_SESSIONS,
    )


@main_bp.route("/records/edit/<int:record_id>", methods=["GET", "POST"])
def edit_record(record_id: int):
    """Edits an existing daily mess record using weight-based (kg) validation."""
    record = db.session.get(MessRecord, record_id)
    if not record:
        flash(f"Record #{record_id} not found.", "danger")
        return redirect(url_for("main.records"))

    if request.method == "POST":
        try:
            record_date_raw = request.form.get("record_date", "").strip()
            meal_type = request.form.get("meal_type", "").strip()
            menu_name = request.form.get("menu_name", "").strip()
            prepared_raw = request.form.get("food_prepared_kg", "").strip()
            served_raw = request.form.get("food_served_kg", "").strip()
            waste_raw = request.form.get("food_waste_kg", "").strip()
            notes = request.form.get("notes", "").strip()

            if not record_date_raw or not meal_type or not menu_name or not prepared_raw:
                flash("Please fill in all required fields.", "danger")
                return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)

            if meal_type not in VALID_MEAL_SESSIONS:
                flash("Validation Error: Invalid meal session.", "danger")
                return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)

            try:
                record_date = datetime.strptime(record_date_raw, "%Y-%m-%d").date()
            except ValueError:
                flash("Validation Error: Invalid date format.", "danger")
                return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)

            food_prepared_kg = round(float(prepared_raw), 2)
            if food_prepared_kg <= 0:
                flash("Food prepared weight must be greater than zero kg.", "danger")
                return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)
            if food_prepared_kg > MAX_MEAL_WEIGHT_KG:
                flash(f"Food prepared weight exceeds limit ({MAX_MEAL_WEIGHT_KG:.0f} kg).", "danger")
                return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)

            if served_raw != "":
                food_served_kg = round(float(served_raw), 2)
                if food_served_kg < 0:
                    flash("Validation Error: Food served weight cannot be negative.", "danger")
                    return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)
                if food_served_kg > food_prepared_kg:
                    flash("Validation Error: Food served (kg) cannot exceed food prepared (kg).", "danger")
                    return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)
            else:
                food_served_kg = None

            if waste_raw != "":
                food_waste_kg = round(float(waste_raw), 2)
                if food_waste_kg < 0:
                    flash("Validation Error: Food waste weight cannot be negative.", "danger")
                    return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)
                if food_waste_kg > food_prepared_kg:
                    flash("Validation Error: Leftover waste (kg) cannot exceed food prepared (kg).", "danger")
                    return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)
            else:
                food_waste_kg = None

            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            day_name = days[record_date.weekday()]

            record.record_date = record_date
            record.day_of_week = day_name
            record.meal_type = meal_type
            record.menu_name = menu_name
            record.food_prepared_kg = food_prepared_kg
            record.food_served_kg = food_served_kg
            record.food_waste_kg = food_waste_kg
            record.notes = notes
            record.calculate_waste()

            _sync_surplus_advisory(record)

            db.session.commit()
            flash(f"Record #{record.id} updated successfully!", "success")
            return redirect(url_for("main.records"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating record: {str(e)}", "danger")

    return render_template("edit_entry.html", record=record, valid_sessions=VALID_MEAL_SESSIONS)


@main_bp.route("/records/delete/<int:record_id>", methods=["POST"])
def delete_record(record_id: int):
    """Deletes a mess record by ID."""
    record = db.session.get(MessRecord, record_id)
    if record:
        try:
            db.session.delete(record)
            db.session.commit()
            flash(f"Record #{record_id} was successfully deleted.", "success")
        except Exception as e:
            db.session.rollback()
            flash(f"Error deleting record: {str(e)}", "danger")
    else:
        flash(f"Record #{record_id} not found.", "danger")
    return redirect(url_for("main.records"))


@main_bp.route("/surplus")
def surplus():
    """Surplus Food Advisory and Verification view (kg-based batches >= 2.5 kg)."""
    advisories = (
        SurplusAdvisory.query.order_by(SurplusAdvisory.date.desc(), SurplusAdvisory.id.desc())
        .limit(50)
        .all()
    )
    return render_template(
        "surplus.html",
        advisories=advisories,
        surplus_threshold_kg=SURPLUS_THRESHOLD_KG,
    )


@main_bp.route("/surplus/update", methods=["POST"])
def update_surplus():
    """Updates food safety verification status on a surplus batch."""
    try:
        advisory_id = request.form.get("advisory_id")
        status = request.form.get("status")
        verified_by = request.form.get("verified_by", "").strip()
        recipient_org = request.form.get("recipient_organization", "").strip()

        advisory = db.session.get(SurplusAdvisory, int(advisory_id))
        if advisory:
            advisory.status = status
            advisory.food_safety_verified = True
            advisory.verified_by = verified_by
            advisory.recipient_organization = recipient_org
            db.session.commit()
            flash(f"Surplus Batch #{advisory_id} marked as '{status}' by {verified_by}.", "success")
        else:
            flash("Advisory record not found.", "danger")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating surplus advisory: {str(e)}", "danger")

    return redirect(url_for("main.surplus"))
