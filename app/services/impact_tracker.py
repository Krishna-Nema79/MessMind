"""
=============================================================================
MESSMIND — DAILY MESS MEAL LOGGING & FOOD WASTE TRACKING SYSTEM
Module: app/services/impact_tracker.py
Description: Weight-based (kg) Food Waste Reduction Tracking, Impact Analytics,
Cost Savings Calculations, Environmental Conversion Models, and Insights.
All waste figures come directly from actual measured food_waste_kg.
=============================================================================
"""

from datetime import datetime, date
from typing import Dict, Any, Optional
from sqlalchemy import func

from app.extensions import db
from app.models.mess_record import (
    MessRecord,
    SystemSetting,
    VALID_MEAL_SESSIONS,
    DEFAULT_RESIDENT_STUDENTS,
)


class ImpactTracker:
    """
    Core service for weight-based (kg) food waste reduction calculations,
    baseline comparisons, cost savings, and environmental impact metrics.
    """

    DEFAULT_FOOD_COST_PER_KG = 60.0       # Average INR (₹) per kg of prepared hostel mess food
    DEFAULT_CO2_FACTOR = 2.5              # kg CO2e greenhouse gas emissions prevented per kg food waste avoided
    DEFAULT_WATER_FACTOR = 1000.0         # Liters of embedded water conserved per kg food saved
    DEFAULT_BASELINE_CUTOFF = "2026-11-01"

    @classmethod
    def get_settings(cls) -> Dict[str, Any]:
        """Retrieves system configuration settings with sensible fallbacks."""
        cost_str = SystemSetting.get("food_cost_per_kg", str(cls.DEFAULT_FOOD_COST_PER_KG))
        co2_str = SystemSetting.get("co2_factor", str(cls.DEFAULT_CO2_FACTOR))
        water_str = SystemSetting.get("water_factor", str(cls.DEFAULT_WATER_FACTOR))
        cutoff_str = SystemSetting.get("baseline_cutoff_date", cls.DEFAULT_BASELINE_CUTOFF)
        residents_str = SystemSetting.get("resident_students", str(DEFAULT_RESIDENT_STUDENTS))
        mode_str = SystemSetting.get("baseline_mode", "date_cutoff")

        try:
            food_cost = float(cost_str)
        except (ValueError, TypeError):
            food_cost = cls.DEFAULT_FOOD_COST_PER_KG

        try:
            co2_factor = float(co2_str)
        except (ValueError, TypeError):
            co2_factor = cls.DEFAULT_CO2_FACTOR

        try:
            water_factor = float(water_str)
        except (ValueError, TypeError):
            water_factor = cls.DEFAULT_WATER_FACTOR

        try:
            resident_students = int(residents_str)
        except (ValueError, TypeError):
            resident_students = DEFAULT_RESIDENT_STUDENTS

        return {
            "food_cost_per_kg": food_cost,
            "co2_factor": co2_factor,
            "water_factor": water_factor,
            "baseline_cutoff_date": cutoff_str,
            "resident_students": resident_students,
            "baseline_mode": mode_str,
        }

    @classmethod
    def update_settings(cls, data: Dict[str, Any]) -> Dict[str, Any]:
        """Updates and persists configuration settings into the database."""
        if "food_cost_per_kg" in data:
            try:
                val = float(data["food_cost_per_kg"])
                if val > 0:
                    SystemSetting.set("food_cost_per_kg", f"{val:.2f}", "Average cost per kg of prepared food in INR")
            except (ValueError, TypeError):
                pass

        if "resident_students" in data:
            try:
                val = int(data["resident_students"])
                if val > 0:
                    SystemSetting.set("resident_students", str(val), "Hostel resident count represented by mess logs")
            except (ValueError, TypeError):
                pass

        if "baseline_cutoff_date" in data:
            cutoff = str(data["baseline_cutoff_date"]).strip()
            try:
                datetime.strptime(cutoff, "%Y-%m-%d")
                SystemSetting.set("baseline_cutoff_date", cutoff, "Cutoff date separating baseline manual period from tracking period")
            except ValueError:
                pass

        if "baseline_mode" in data:
            mode = str(data["baseline_mode"]).strip()
            if mode in ["date_cutoff", "manual_rate"]:
                SystemSetting.set("baseline_mode", mode, "Baseline calculation mode")

        return cls.get_settings()

    @classmethod
    def _parse_date(cls, date_str: Optional[str]) -> Optional[date]:
        if not date_str:
            return None
        try:
            return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            return None

    @classmethod
    def get_baseline_records_query(cls, cutoff_date_str: str):
        """Returns SQLAlchemy query for completed baseline records measured in kg."""
        base_query = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
        cutoff_dt = cls._parse_date(cutoff_date_str) or date(2026, 11, 1)
        return base_query.filter(MessRecord.record_date < cutoff_dt)

    @classmethod
    def get_current_records_query(
        cls,
        cutoff_date_str: str,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ):
        """Returns SQLAlchemy query for completed current/filtered records measured in kg."""
        curr_query = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
        if start_date or end_date:
            if start_date:
                curr_query = curr_query.filter(MessRecord.record_date >= start_date)
            if end_date:
                curr_query = curr_query.filter(MessRecord.record_date <= end_date)
        else:
            cutoff_dt = cls._parse_date(cutoff_date_str) or date(2026, 11, 1)
            curr_query = curr_query.filter(MessRecord.record_date >= cutoff_dt)
        return curr_query

    @classmethod
    def calculate_summary(cls, start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> Dict[str, Any]:
        """Calculates weight-based (kg) food waste reduction, cost savings, and environmental impact."""
        settings = cls.get_settings()
        cost_per_kg = settings["food_cost_per_kg"]
        co2_factor = settings["co2_factor"]
        water_factor = settings["water_factor"]
        cutoff_str = settings["baseline_cutoff_date"]
        resident_students = settings["resident_students"]

        start_date = cls._parse_date(start_date_str)
        end_date = cls._parse_date(end_date_str)

        # 1. Baseline Period Metrics (kg)
        baseline_records = cls.get_baseline_records_query(cutoff_str).all()
        baseline_count = len(baseline_records)

        if baseline_count > 0:
            baseline_prep_kg = round(sum(float(r.food_prepared_kg or 0.0) for r in baseline_records), 2)
            baseline_served_kg = round(sum(float(r.food_served_kg) for r in baseline_records if r.food_served_kg is not None), 2)
            baseline_waste_kg = round(sum(float(r.food_waste_kg) for r in baseline_records if r.food_waste_kg is not None), 2)
            baseline_unique_dates = len(set(r.record_date for r in baseline_records))
            baseline_waste_rate = (baseline_waste_kg / baseline_prep_kg) if baseline_prep_kg > 0 else 0.0
            baseline_waste_pct = round(baseline_waste_rate * 100.0, 2)
            baseline_avg_waste_per_meal_kg = round(baseline_waste_kg / baseline_count, 2)
            baseline_daily_waste_kg = round(baseline_waste_kg / max(1, baseline_unique_dates), 2)
            baseline_available = True
        else:
            baseline_prep_kg = 0.0
            baseline_served_kg = 0.0
            baseline_waste_kg = 0.0
            baseline_unique_dates = 0
            baseline_waste_rate = 0.20  # 20% fallback baseline reference if no prior records exist
            baseline_waste_pct = 20.0
            baseline_avg_waste_per_meal_kg = 0.0
            baseline_daily_waste_kg = 0.0
            baseline_available = False

        # 2. Current Period Metrics (kg)
        current_records = (
            cls.get_current_records_query(cutoff_str, start_date, end_date)
            .order_by(MessRecord.record_date.asc(), MessRecord.id.asc())
            .all()
        )
        current_count = len(current_records)

        if current_count > 0:
            current_prep_kg = round(sum(float(r.food_prepared_kg or 0.0) for r in current_records), 2)
            current_served_kg = round(sum(float(r.food_served_kg) for r in current_records if r.food_served_kg is not None), 2)
            current_waste_kg = round(sum(float(r.food_waste_kg) for r in current_records if r.food_waste_kg is not None), 2)
            current_unique_dates = len(set(r.record_date for r in current_records))
            current_waste_rate = (current_waste_kg / current_prep_kg) if current_prep_kg > 0 else 0.0
            current_waste_pct = round(current_waste_rate * 100.0, 2)
            current_avg_waste_per_meal_kg = round(current_waste_kg / current_count, 2)
            current_daily_waste_kg = round(current_waste_kg / max(1, current_unique_dates), 2)
        else:
            current_prep_kg = 0.0
            current_served_kg = 0.0
            current_waste_kg = 0.0
            current_unique_dates = 0
            current_waste_rate = 0.0
            current_waste_pct = 0.0
            current_avg_waste_per_meal_kg = 0.0
            current_daily_waste_kg = 0.0

        # 3. Core Reduction Calculations (Weighted by prepared kg)
        expected_waste_kg_full = current_prep_kg * baseline_waste_rate
        expected_waste_kg = round(expected_waste_kg_full, 2)

        if baseline_waste_rate > 0 and current_prep_kg > 0:
            reduction_percentage = round(
                ((baseline_waste_rate - current_waste_rate) / baseline_waste_rate) * 100.0,
                2,
            )
            reduction_percentage = min(100.0, max(0.0, reduction_percentage))
            food_saved_kg = round(max(0.0, expected_waste_kg_full - current_waste_kg), 2)
        else:
            reduction_percentage = 0.0
            food_saved_kg = 0.0

        # 4. Daily, Weekly, and Monthly Reduction Pace (kg)
        days_factor = max(1, current_unique_dates)
        daily_reduction_kg = round(food_saved_kg / days_factor, 2) if food_saved_kg > 0 else 0.0
        weekly_reduction_kg = round(daily_reduction_kg * 7, 2)
        monthly_reduction_kg = round(daily_reduction_kg * 30, 2)

        # 5. Cost Savings (INR ₹) directly from kg saved
        total_money_saved = round(food_saved_kg * cost_per_kg, 2)
        daily_money_saved = round(daily_reduction_kg * cost_per_kg, 2)
        weekly_money_saved = round(weekly_reduction_kg * cost_per_kg, 2)
        monthly_money_saved = round(monthly_reduction_kg * cost_per_kg, 2)
        annual_projected_savings = round(daily_money_saved * 365, 2)

        # 6. Environmental Impact Estimates
        co2_prevented_kg = round(food_saved_kg * co2_factor, 2)
        water_conserved_liters = round(food_saved_kg * water_factor, 0)
        landfill_diverted_kg = food_saved_kg

        # 7. Overall System Totals (All Completed Records)
        all_completed = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None)).all()
        grand_count = len(all_completed)
        grand_total_prep_kg = round(sum(float(r.food_prepared_kg or 0.0) for r in all_completed), 2)
        grand_total_served_kg = round(sum(float(r.food_served_kg) for r in all_completed if r.food_served_kg is not None), 2)
        grand_total_waste_kg = round(sum(float(r.food_waste_kg) for r in all_completed if r.food_waste_kg is not None), 2)
        grand_avg_waste_per_meal_kg = round(grand_total_waste_kg / grand_count, 2) if grand_count > 0 else 0.0
        grand_waste_pct = round((grand_total_waste_kg / grand_total_prep_kg) * 100.0, 2) if grand_total_prep_kg > 0 else 0.0

        return {
            "reduction_percentage": reduction_percentage,
            "total_food_saved_kg": food_saved_kg,
            "total_waste_generated_kg": current_waste_kg,
            "total_money_saved": total_money_saved,
            "avg_waste_per_meal_kg": current_avg_waste_per_meal_kg,
            "resident_students": resident_students,

            "daily_reduction_kg": daily_reduction_kg,
            "weekly_reduction_kg": weekly_reduction_kg,
            "monthly_reduction_kg": monthly_reduction_kg,

            "cost_per_kg": cost_per_kg,
            "daily_money_saved": daily_money_saved,
            "weekly_money_saved": weekly_money_saved,
            "monthly_money_saved": monthly_money_saved,
            "annual_projected_savings": annual_projected_savings,

            "co2_prevented_kg": co2_prevented_kg,
            "water_conserved_liters": water_conserved_liters,
            "landfill_diverted_kg": landfill_diverted_kg,
            "co2_factor": co2_factor,
            "water_factor": water_factor,

            "baseline": {
                "available": baseline_available,
                "cutoff_date": cutoff_str,
                "mode": settings["baseline_mode"],
                "record_count": baseline_count,
                "unique_days": baseline_unique_dates,
                "prepared_kg": baseline_prep_kg,
                "served_kg": baseline_served_kg,
                "waste_kg": baseline_waste_kg,
                "waste_percentage": baseline_waste_pct,
                "avg_waste_per_meal_kg": baseline_avg_waste_per_meal_kg,
                "daily_avg_waste_kg": baseline_daily_waste_kg,
            },

            "current": {
                "record_count": current_count,
                "unique_days": current_unique_dates,
                "prepared_kg": current_prep_kg,
                "served_kg": current_served_kg,
                "waste_kg": current_waste_kg,
                "waste_percentage": current_waste_pct,
                "avg_waste_per_meal_kg": current_avg_waste_per_meal_kg,
                "daily_avg_waste_kg": current_daily_waste_kg,
                "expected_waste_kg": expected_waste_kg,
            },

            "all_time": {
                "total_records": grand_count,
                "total_prepared_kg": grand_total_prep_kg,
                "total_served_kg": grand_total_served_kg,
                "total_waste_kg": grand_total_waste_kg,
                "avg_waste_per_meal_kg": grand_avg_waste_per_meal_kg,
                "waste_percentage": grand_waste_pct,
            },
        }

    @classmethod
    def get_charts_data(cls, start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> Dict[str, Any]:
        """Generates Chart.js datasets strictly in kilograms across all 4 meal sessions."""
        settings = cls.get_settings()
        cutoff_str = settings["baseline_cutoff_date"]
        start_date = cls._parse_date(start_date_str)
        end_date = cls._parse_date(end_date_str)

        sessions = list(VALID_MEAL_SESSIONS)
        baseline_session_rates = []
        current_session_rates = []
        baseline_session_avg_kg = []
        current_session_avg_kg = []

        b_records = cls.get_baseline_records_query(cutoff_str).all()
        c_records = cls.get_current_records_query(cutoff_str, start_date, end_date).all()

        for s in sessions:
            b_sess = [r for r in b_records if r.meal_type.lower() == s.lower()]
            if b_sess:
                b_prep = sum(float(r.food_prepared_kg or 0.0) for r in b_sess)
                b_waste = sum(float(r.food_waste_kg or 0.0) for r in b_sess)
                rate = round((b_waste / b_prep) * 100.0, 1) if b_prep > 0 else 0.0
                avg_kg = round(b_waste / len(b_sess), 2)
            else:
                rate = 0.0
                avg_kg = 0.0
            baseline_session_rates.append(rate)
            baseline_session_avg_kg.append(avg_kg)

            c_sess = [r for r in c_records if r.meal_type.lower() == s.lower()]
            if c_sess:
                c_prep = sum(float(r.food_prepared_kg or 0.0) for r in c_sess)
                c_waste = sum(float(r.food_waste_kg or 0.0) for r in c_sess)
                rate = round((c_waste / c_prep) * 100.0, 1) if c_prep > 0 else 0.0
                avg_kg = round(c_waste / len(c_sess), 2)
            else:
                rate = 0.0
                avg_kg = 0.0
            current_session_rates.append(rate)
            current_session_avg_kg.append(avg_kg)

        chart1_baseline_vs_current = {
            "labels": sessions,
            "baseline_rates": baseline_session_rates,
            "current_rates": current_session_rates,
            "baseline_avg_kg": baseline_session_avg_kg,
            "current_avg_kg": current_session_avg_kg,
        }

        # Weekly Food Waste Reduction Trend (Recent 10 weeks)
        completed_query = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
        if start_date:
            completed_query = completed_query.filter(MessRecord.record_date >= start_date)
        if end_date:
            completed_query = completed_query.filter(MessRecord.record_date <= end_date)
        all_completed = completed_query.order_by(MessRecord.record_date.asc()).all()
        if not all_completed:
            all_completed = (
                MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
                .order_by(MessRecord.record_date.asc())
                .all()
            )

        b_prep_total = sum(float(r.food_prepared_kg or 0.0) for r in b_records) if b_records else 0.0
        b_waste_total = sum(float(r.food_waste_kg or 0.0) for r in b_records) if b_records else 0.0
        b_rate = (b_waste_total / b_prep_total) if b_prep_total > 0 else 0.20

        weekly_buckets: Dict[str, Dict[str, Any]] = {}
        for r in all_completed:
            yr, wk, _ = r.record_date.isocalendar()
            week_key = f"{yr}-W{wk:02d}"
            if week_key not in weekly_buckets:
                weekly_buckets[week_key] = {
                    "label": f"Wk {wk}",
                    "prep_kg": 0.0,
                    "waste_kg": 0.0,
                }
            weekly_buckets[week_key]["prep_kg"] += float(r.food_prepared_kg or 0.0)
            weekly_buckets[week_key]["waste_kg"] += float(r.food_waste_kg or 0.0)

        sorted_weeks = sorted(weekly_buckets.keys())[-10:]
        week_labels = []
        week_actual_waste_kg = []
        week_expected_baseline_kg = []
        week_saved_kg = []
        week_reduction_pcts = []

        for wk_key in sorted_weeks:
            b = weekly_buckets[wk_key]
            prep_kg = b["prep_kg"]
            act_kg = round(b["waste_kg"], 2)
            exp_kg = round(prep_kg * b_rate, 2)
            saved_kg = round(max(0.0, exp_kg - act_kg), 2)
            pct = round(((exp_kg - act_kg) / exp_kg) * 100.0, 1) if exp_kg > 0 else 0.0

            week_labels.append(b["label"])
            week_actual_waste_kg.append(act_kg)
            week_expected_baseline_kg.append(exp_kg)
            week_saved_kg.append(saved_kg)
            week_reduction_pcts.append(pct)

        chart2_weekly_reduction = {
            "labels": week_labels,
            "actual_waste_kg": week_actual_waste_kg,
            "baseline_waste_kg": week_expected_baseline_kg,
            "food_saved_kg": week_saved_kg,
            "reduction_percentages": week_reduction_pcts,
        }

        # Monthly Reduction % & Waste Rate Trend
        monthly_buckets: Dict[str, Dict[str, Any]] = {}
        for r in all_completed:
            m_key = r.record_date.strftime("%Y-%m")
            m_label = r.record_date.strftime("%b %y")
            if m_key not in monthly_buckets:
                monthly_buckets[m_key] = {"label": m_label, "prep_kg": 0.0, "waste_kg": 0.0}
            monthly_buckets[m_key]["prep_kg"] += float(r.food_prepared_kg or 0.0)
            monthly_buckets[m_key]["waste_kg"] += float(r.food_waste_kg or 0.0)

        month_keys = sorted(monthly_buckets.keys())[-6:]
        month_labels = []
        month_waste_rates = []
        month_reduction_pcts = []

        for mk in month_keys:
            m = monthly_buckets[mk]
            prep_kg = m["prep_kg"]
            waste_kg = m["waste_kg"]
            rate = round((waste_kg / prep_kg) * 100.0, 1) if prep_kg > 0 else 0.0
            red = round(((b_rate - (waste_kg / prep_kg)) / b_rate) * 100.0, 1) if (b_rate > 0 and prep_kg > 0) else 0.0

            month_labels.append(m["label"])
            month_waste_rates.append(rate)
            month_reduction_pcts.append(red)

        chart3_monthly_reduction = {
            "labels": month_labels,
            "waste_rates": month_waste_rates,
            "reduction_percentages": month_reduction_pcts,
            "baseline_target_rate": round(b_rate * 100.0, 1),
        }

        # Recent 16 completed sessions: Prepared vs Served vs Actual Waste (kg)
        trend_query = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None))
        if start_date:
            trend_query = trend_query.filter(MessRecord.record_date >= start_date)
        if end_date:
            trend_query = trend_query.filter(MessRecord.record_date <= end_date)

        recent_records = (
            trend_query
            .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
            .limit(16)
            .all()
        )
        recent_records = list(reversed(recent_records))

        chart4_prep_vs_waste = {
            "labels": [f"{r.record_date.strftime('%d %b')} ({r.meal_type[:1]})" for r in recent_records],
            "prepared_kg": [round(float(r.food_prepared_kg), 2) for r in recent_records],
            "served_kg": [round(float(r.food_served_kg), 2) if r.food_served_kg is not None else None for r in recent_records],
            "waste_kg": [round(float(r.food_waste_kg), 2) for r in recent_records],
        }

        return {
            "baseline_vs_current": chart1_baseline_vs_current,
            "weekly_reduction": chart2_weekly_reduction,
            "monthly_reduction": chart3_monthly_reduction,
            "prep_vs_waste": chart4_prep_vs_waste,
        }

    @classmethod
    def get_insights(cls) -> Dict[str, Any]:
        """Discovers weight-based (kg) waste patterns across sessions, weekdays, and menus."""
        all_completed = MessRecord.query.filter(MessRecord.food_waste_kg.isnot(None)).all()
        if not all_completed:
            return {
                "highest_waste_meal": "No data",
                "highest_waste_meal_kg": 0.0,
                "highest_waste_meal_share": 0.0,
                "highest_waste_day": "No data",
                "highest_waste_day_rate": 0.0,
                "highest_waste_day_avg_kg": 0.0,
                "top_wasted_menus": [],
                "portioning_impact_note": "Awaiting kitchen weight logging data.",
            }

        session_waste_kg: Dict[str, float] = {}
        for r in all_completed:
            session_waste_kg[r.meal_type] = session_waste_kg.get(r.meal_type, 0.0) + float(r.food_waste_kg or 0.0)

        highest_session = max(session_waste_kg.items(), key=lambda x: x[1])[0]
        sess_waste_val = round(session_waste_kg[highest_session], 2)
        total_w = sum(session_waste_kg.values())
        sess_pct_of_total = round((sess_waste_val / total_w) * 100.0, 1) if total_w > 0 else 0.0

        day_waste_kg: Dict[str, float] = {}
        day_prep_kg: Dict[str, float] = {}
        day_count: Dict[str, int] = {}
        for r in all_completed:
            day_waste_kg[r.day_of_week] = day_waste_kg.get(r.day_of_week, 0.0) + float(r.food_waste_kg or 0.0)
            day_prep_kg[r.day_of_week] = day_prep_kg.get(r.day_of_week, 0.0) + float(r.food_prepared_kg or 0.0)
            day_count[r.day_of_week] = day_count.get(r.day_of_week, 0) + 1

        highest_day = max(day_waste_kg.items(), key=lambda x: x[1])[0]
        day_rate = round((day_waste_kg[highest_day] / max(0.01, day_prep_kg[highest_day])) * 100.0, 1)
        day_avg_kg = round(day_waste_kg[highest_day] / max(1, day_count[highest_day]), 2)

        menu_stats = (
            db.session.query(
                MessRecord.menu_name,
                func.sum(MessRecord.food_waste_kg).label("total_waste_kg"),
                func.avg(MessRecord.food_waste_kg).label("avg_waste_kg"),
                func.avg(MessRecord.waste_percentage).label("avg_waste_pct"),
                func.count(MessRecord.id).label("occurrences"),
            )
            .filter(MessRecord.food_waste_kg.isnot(None))
            .group_by(MessRecord.menu_name)
            .order_by(func.sum(MessRecord.food_waste_kg).desc())
            .limit(5)
            .all()
        )

        top_menus = [
            {
                "menu_name": m[0],
                "total_waste_kg": round(float(m[1] or 0.0), 2),
                "avg_waste_kg": round(float(m[2] or 0.0), 2),
                "avg_waste_pct": round(float(m[3] or 0.0), 1),
                "occurrences": int(m[4]),
            }
            for m in menu_stats
        ]

        well_managed = [r for r in all_completed if (r.waste_percentage or 0.0) <= 10.0]
        well_managed_count = len(well_managed)
        total_count = len(all_completed)
        well_managed_pct = round((well_managed_count / total_count) * 100.0, 1)
        portioning_note = (
            f"{well_managed_count} out of {total_count} logged dining sessions ({well_managed_pct}%) achieved a well-managed waste rate of 10% or less by weight."
        )

        return {
            "highest_waste_meal": highest_session,
            "highest_waste_meal_kg": sess_waste_val,
            "highest_waste_meal_share": sess_pct_of_total,
            "highest_waste_day": highest_day,
            "highest_waste_day_rate": day_rate,
            "highest_waste_day_avg_kg": day_avg_kg,
            "top_wasted_menus": top_menus,
            "portioning_impact_note": portioning_note,
        }
