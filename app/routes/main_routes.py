"""
=============================================================================
AI-POWERED FOOD WASTE PREDICTION SYSTEM
Module: app/routes/main_routes.py
Description: Main UI routes for Dashboard, Data Entry, Prediction,
Analytics, Records, and Surplus Food Advisory with robust validation,
security sanitization, and database pagination.
=============================================================================
"""

from datetime import datetime, date, timedelta
from flask import Blueprint, render_template, request, redirect, url_for, flash
from sqlalchemy import func

from app.extensions import db
from app.models.mess_record import MessRecord, SurplusAdvisory, SystemSetting
from app.services.impact_tracker import ImpactTracker

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    """Root route redirects to dashboard."""
    return redirect(url_for("main.dashboard"))


@main_bp.route("/dashboard")
def dashboard():
    """SaaS Dashboard view with live KPI cards, Impact Overview, and Chart.js graphs."""
    total_records = MessRecord.query.count()
    completed_records = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None)).count()
    ongoing_records = MessRecord.query.filter(MessRecord.consumed_meals.is_(None)).count()

    # Operational metrics (excluding synthetic QA stress tests)
    op_filter = (MessRecord.id != 186, MessRecord.prepared_meals <= 1000)

    if total_records > 0:
        total_prepared = db.session.query(func.sum(MessRecord.prepared_meals)).filter(*op_filter).scalar() or 0
        total_consumed = db.session.query(func.sum(MessRecord.consumed_meals)).filter(MessRecord.consumed_meals.isnot(None), *op_filter).scalar() or 0
        total_wasted = db.session.query(func.sum(MessRecord.wasted_meals)).filter(MessRecord.wasted_meals.isnot(None), *op_filter).scalar() or 0
        completed_prep = db.session.query(func.sum(MessRecord.prepared_meals)).filter(MessRecord.consumed_meals.isnot(None), *op_filter).scalar() or 0
        waste_pct = round((total_wasted / completed_prep) * 100, 2) if completed_prep > 0 else 0.0
    else:
        total_prepared = 0
        total_consumed = 0
        total_wasted = 0
        waste_pct = 0.0

    stats = {
        "total_prepared": total_prepared,
        "total_consumed": total_consumed,
        "total_wasted": total_wasted,
        "waste_percentage": waste_pct,
        "total_records": total_records,
        "completed_records": completed_records,
        "ongoing_records": ongoing_records,
    }

    # Food Waste Reduction & Impact Tracking Summary
    impact_summary = ImpactTracker.calculate_summary()
    insights = ImpactTracker.get_insights()

    # Get recent 8 mess logs
    recent_records = (
        MessRecord.query.order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
        .limit(8)
        .all()
    )

    # Meal-wise operational breakdown (Breakfast, Lunch, Dinner)
    meal_rows = (
        db.session.query(
            MessRecord.meal_type,
            func.count(MessRecord.id),
            func.sum(MessRecord.prepared_meals),
            func.sum(MessRecord.consumed_meals),
            func.sum(MessRecord.wasted_meals),
        )
        .filter(MessRecord.consumed_meals.isnot(None), *op_filter)
        .group_by(MessRecord.meal_type)
        .all()
    )
    meal_map = {row[0]: row for row in meal_rows}
    meal_breakdown = []
    for session_name in ("Breakfast", "Lunch", "Dinner"):
        row = meal_map.get(session_name)
        if row and (row[2] or 0) > 0:
            prep = int(row[2] or 0)
            cons = int(row[3] or 0)
            waste = int(row[4] or 0)
            pct = round((waste / prep) * 100, 1)
            meal_breakdown.append({
                "meal_type": session_name,
                "sessions": int(row[1]),
                "prepared": prep,
                "consumed": cons,
                "wasted": waste,
                "waste_pct": pct,
            })

    # Today's or Latest Service Day snapshot
    today_dt = date.today()
    today_records = (
        MessRecord.query.filter(MessRecord.record_date == today_dt, *op_filter)
        .order_by(MessRecord.id.asc())
        .all()
    )
    is_today_data = len(today_records) > 0
    latest_date = today_dt if is_today_data else (
        db.session.query(func.max(MessRecord.record_date)).filter(*op_filter).scalar()
    )
    if not is_today_data and latest_date:
        today_records = (
            MessRecord.query.filter(MessRecord.record_date == latest_date, *op_filter)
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


@main_bp.route("/entry", methods=["GET", "POST"])
def entry():
    """Daily Data Entry form handling with duplicate prevention and boundary validation."""
    today_str = date.today().strftime("%Y-%m-%d")

    prefill_date = request.args.get("date", today_str)
    prefill_meal = request.args.get("meal", "Lunch")
    prefill_menu = request.args.get("menu", "")
    prefill_att = request.args.get("att", "")
    prefill_prep = request.args.get("prep", "")

    if request.method == "POST":
        try:
            record_date_raw = request.form.get("record_date")
            meal_type = request.form.get("meal_type")
            menu_name = request.form.get("menu_name", "").strip()
            attendance_raw = request.form.get("attendance")
            prepared_meals_raw = request.form.get("prepared_meals")
            consumed_meals_raw = request.form.get("consumed_meals", "").strip()
            notes = request.form.get("notes", "").strip()

            # 1. Required fields presence check
            if not record_date_raw or not meal_type or not menu_name or not attendance_raw or not prepared_meals_raw:
                flash("Please fill in all required fields (Date, Meal, Menu, Attendance, Prepared).", "danger")
                return render_template("entry.html", today_str=today_str)

            # 2. Date parsing validation
            try:
                record_date = datetime.strptime(record_date_raw, "%Y-%m-%d").date()
            except ValueError:
                flash("Validation Error: Invalid date format. Please use YYYY-MM-DD.", "danger")
                return render_template("entry.html", today_str=today_str)

            # 3. Numeric bounds validation
            attendance = int(attendance_raw)
            prepared_meals = int(prepared_meals_raw)

            if attendance <= 0 or prepared_meals <= 0:
                flash("Validation Error: Attendance and Prepared Meals must be greater than zero.", "danger")
                return render_template("entry.html", today_str=today_str)

            if attendance > 5000 or prepared_meals > 5000:
                flash("Validation Error: Attendance and Prepared Meals exceed standard hostel limits (max 5,000).", "danger")
                return render_template("entry.html", today_str=today_str)

            # 4. Duplicate submission check (One record per session per day)
            existing_duplicate = MessRecord.query.filter_by(record_date=record_date, meal_type=meal_type).first()
            if existing_duplicate:
                flash(
                    f"Duplicate Notice: A log for {meal_type} on {record_date} already exists (Record #{existing_duplicate.id}). "
                    "Redirected to edit page to update the existing record.",
                    "warning"
                )
                return redirect(url_for("main.edit_record", record_id=existing_duplicate.id))

            # 5. Consumed meals validation
            if consumed_meals_raw != "":
                consumed_meals = int(consumed_meals_raw)
                if consumed_meals < 0:
                    flash("Validation Error: Consumed meals cannot be negative!", "danger")
                    return render_template(
                        "entry.html",
                        today_str=prefill_date,
                        prefill_meal=meal_type,
                        prefill_menu=menu_name,
                        prefill_att=attendance,
                        prefill_prep=prepared_meals,
                    )
                if consumed_meals > prepared_meals:
                    flash("Validation Error: Consumed meals cannot exceed prepared meals!", "danger")
                    return render_template(
                        "entry.html",
                        today_str=prefill_date,
                        prefill_meal=meal_type,
                        prefill_menu=menu_name,
                        prefill_att=attendance,
                        prefill_prep=prepared_meals,
                    )
            else:
                consumed_meals = None

            # Day of week
            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            day_name = days[record_date.weekday()]

            record = MessRecord(
                record_date=record_date,
                day_of_week=day_name,
                meal_type=meal_type,
                menu_name=menu_name,
                attendance=attendance,
                prepared_meals=prepared_meals,
                consumed_meals=consumed_meals,
                notes=notes,
            )
            # Compute actual waste
            record.calculate_waste()

            db.session.add(record)
            db.session.commit()

            # Auto-flag surplus advisory ONLY IF actual waste is known and high (>= 20 portions)
            if record.wasted_meals is not None and record.wasted_meals >= 20:
                advisory = SurplusAdvisory(
                    record_id=record.id,
                    date=record_date,
                    meal_type=meal_type,
                    surplus_quantity=record.wasted_meals,
                    status="Pending Review",
                    food_safety_verified=False,
                    advisory_notes=f"Flagged automatically from kitchen log for {menu_name}."
                )
                db.session.add(advisory)
                db.session.commit()
                flash(f"Record #{record.id} saved! High surplus ({record.wasted_meals} meals) flagged for safety review in Surplus Advisory.", "warning")
            elif record.consumed_meals is None:
                flash(f"Kitchen preparation for {menu_name} ({prepared_meals} meals) saved as Ongoing! Log actual consumption once meal finishes.", "info")
            else:
                flash(f"Mess log for {menu_name} ({meal_type}) recorded successfully! Actual waste: {record.wasted_meals} meals ({record.waste_percentage}%).", "success")

            return redirect(url_for("main.dashboard"))

        except Exception as e:
            db.session.rollback()
            flash(f"An error occurred while saving: {str(e)}", "danger")

    return render_template(
        "entry.html",
        today_str=prefill_date,
        prefill_meal=prefill_meal,
        prefill_menu=prefill_menu,
        prefill_att=prefill_att,
        prefill_prep=prefill_prep,
    )


@main_bp.route("/predict", methods=["GET", "POST"])
def predict():
    """Redirect to dashboard as AI/ML prediction functionality has been retired."""
    flash("The AI demand prediction feature has been retired. MessMind is focused on Daily Meal Logging and Waste Tracking.", "info")
    return redirect(url_for("main.dashboard"))


@main_bp.route("/analytics")
def analytics():
    """Waste Analytics page displaying actual aggregated metrics and impact reduction data."""
    start_date_str = request.args.get("start_date", "").strip()
    end_date_str = request.args.get("end_date", "").strip()

    total_records = MessRecord.query.count()
    completed_records = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None)).count()

    op_filter = (MessRecord.id != 186, MessRecord.prepared_meals <= 1000)

    if completed_records > 0:
        # 1. Daily average waste (operational records only)
        total_wasted = (
            db.session.query(func.sum(MessRecord.wasted_meals))
            .filter(MessRecord.wasted_meals.isnot(None), *op_filter)
            .scalar() or 0
        )
        unique_days = (
            db.session.query(func.count(func.distinct(MessRecord.record_date)))
            .filter(MessRecord.consumed_meals.isnot(None), *op_filter)
            .scalar() or 1
        )
        daily_avg_waste = int(total_wasted / max(1, unique_days))

        # 2. Weekly waste rate (last 7 recorded distinct dates)
        recent_7_dates = (
            db.session.query(MessRecord.record_date)
            .filter(MessRecord.consumed_meals.isnot(None), *op_filter)
            .distinct()
            .order_by(MessRecord.record_date.desc())
            .limit(7)
            .all()
        )
        date_list = [d[0] for d in recent_7_dates]
        if date_list:
            w_prep = db.session.query(func.sum(MessRecord.prepared_meals)).filter(MessRecord.record_date.in_(date_list), MessRecord.consumed_meals.isnot(None), *op_filter).scalar() or 0
            w_waste = db.session.query(func.sum(MessRecord.wasted_meals)).filter(MessRecord.record_date.in_(date_list), MessRecord.consumed_meals.isnot(None), *op_filter).scalar() or 0
            weekly_waste_pct = round((w_waste / w_prep) * 100, 2) if w_prep > 0 else 0.0
        else:
            weekly_waste_pct = 0.0

        # 3. Monthly cumulative waste (last 60 days)
        sixty_days_ago = date.today() - timedelta(days=60)
        monthly_total_waste = (
            db.session.query(func.sum(MessRecord.wasted_meals))
            .filter(MessRecord.record_date >= sixty_days_ago, MessRecord.wasted_meals.isnot(None), *op_filter)
            .scalar() or total_wasted
        )
    else:
        daily_avg_waste = 0
        weekly_waste_pct = 0.0
        monthly_total_waste = 0

    analytics_data = {
        "daily_avg_waste": daily_avg_waste,
        "weekly_waste_pct": weekly_waste_pct,
        "monthly_total_waste": monthly_total_waste,
        "total_records": total_records,
        "completed_records": completed_records,
    }

    # Food Waste Reduction & Impact Analysis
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
    """Printable and executive view of the Food Waste Impact Audit Report."""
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
        generated_at=now_str
    )


@main_bp.route("/records")
def records():
    """Historical records table view with date & meal filters and pagination."""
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

    # Paginate efficiently (20 records per page)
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
    )


@main_bp.route("/records/edit/<int:record_id>", methods=["GET", "POST"])
def edit_record(record_id: int):
    """Edits an existing daily mess record, computing actual waste when consumed meals is entered."""
    record = db.session.get(MessRecord, record_id)
    if not record:
        flash(f"Record #{record_id} not found.", "danger")
        return redirect(url_for("main.records"))

    if request.method == "POST":
        try:
            record_date_raw = request.form.get("record_date")
            meal_type = request.form.get("meal_type")
            menu_name = request.form.get("menu_name", "").strip()
            attendance_raw = request.form.get("attendance", "0")
            prepared_meals_raw = request.form.get("prepared_meals", "0")
            consumed_meals_raw = request.form.get("consumed_meals", "").strip()
            notes = request.form.get("notes", "").strip()

            if not record_date_raw or not meal_type or not menu_name:
                flash("Please fill in valid required fields.", "danger")
                return render_template("edit_entry.html", record=record)

            try:
                record_date = datetime.strptime(record_date_raw, "%Y-%m-%d").date()
            except ValueError:
                flash("Validation Error: Invalid date format.", "danger")
                return render_template("edit_entry.html", record=record)

            attendance = int(attendance_raw)
            prepared_meals = int(prepared_meals_raw)

            if attendance <= 0 or prepared_meals <= 0:
                flash("Attendance and Prepared Meals must be greater than zero.", "danger")
                return render_template("edit_entry.html", record=record)

            if attendance > 5000 or prepared_meals > 5000:
                flash("Attendance and Prepared Meals exceed reasonable capacity (limit: 5,000).", "danger")
                return render_template("edit_entry.html", record=record)

            # Consumed meals handling
            if consumed_meals_raw != "":
                consumed_meals = int(consumed_meals_raw)
                if consumed_meals < 0:
                    flash("Validation Error: Consumed meals cannot be negative!", "danger")
                    return render_template("edit_entry.html", record=record)
                if consumed_meals > prepared_meals:
                    flash("Validation Error: Consumed meals cannot exceed prepared meals!", "danger")
                    return render_template("edit_entry.html", record=record)
            else:
                consumed_meals = None

            days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
            day_name = days[record_date.weekday()]

            record.record_date = record_date
            record.day_of_week = day_name
            record.meal_type = meal_type
            record.menu_name = menu_name
            record.attendance = attendance
            record.prepared_meals = prepared_meals
            record.consumed_meals = consumed_meals
            record.notes = notes

            # Recalculate waste, planned surplus, and prediction error
            record.calculate_waste()

            # Update or flag related surplus advisory if waste is known and high (>= 20)
            if record.wasted_meals is not None and record.wasted_meals >= 20:
                existing_advisory = SurplusAdvisory.query.filter_by(record_id=record.id).first()
                if existing_advisory:
                    existing_advisory.surplus_quantity = record.wasted_meals
                    existing_advisory.date = record_date
                    existing_advisory.meal_type = meal_type
                else:
                    advisory = SurplusAdvisory(
                        record_id=record.id,
                        date=record_date,
                        meal_type=meal_type,
                        surplus_quantity=record.wasted_meals,
                        status="Pending Review",
                        food_safety_verified=False,
                        advisory_notes=f"Flagged from updated kitchen log for {menu_name}."
                    )
                    db.session.add(advisory)

            db.session.commit()
            flash(f"Record #{record.id} updated successfully!", "success")
            return redirect(url_for("main.records"))
        except Exception as e:
            db.session.rollback()
            flash(f"Error updating record: {str(e)}", "danger")

    return render_template("edit_entry.html", record=record)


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
    """Surplus Food Advisory and Verification view."""
    advisories = (
        SurplusAdvisory.query.order_by(SurplusAdvisory.date.desc(), SurplusAdvisory.id.desc())
        .limit(50)
        .all()
    )
    return render_template("surplus.html", advisories=advisories)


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
