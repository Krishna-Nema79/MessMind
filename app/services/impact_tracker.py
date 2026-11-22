"""
=============================================================================
AI-POWERED FOOD WASTE PREDICTION SYSTEM
Module: app/services/impact_tracker.py
Description: Food Waste Reduction Tracking, Impact Analytics, Cost Savings
Calculations, Environmental Conversion Models, and Automated Insights.
=============================================================================
"""

import math
from datetime import datetime, date, timedelta
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy import func, or_

from app.extensions import db
from app.models.mess_record import MessRecord, SystemSetting


class ImpactTracker:
    """
    Core engine for food waste reduction calculations, baseline comparisons,
    cost savings, and environmental impact assessment.
    """

    # Standard international estimation factors (FAO / UNEP / EPA WARM)
    DEFAULT_FOOD_COST_PER_KG = 60.0       # Average INR (₹) per kg of prepared institutional mess food
    DEFAULT_MEAL_WEIGHT_KG = 0.45         # Average edible weight per cooked mess plate/portion (450g)
    DEFAULT_CO2_FACTOR = 2.5              # kg CO2e greenhouse gas emissions prevented per kg food waste avoided
    DEFAULT_WATER_FACTOR = 1000.0         # Liters of embedded agricultural/cooking water conserved per kg food saved
    DEFAULT_BASELINE_CUTOFF = "2026-11-01" # Default historical cutoff date separating baseline from system implementation

    @classmethod
    def get_settings(cls) -> Dict[str, Any]:
        """Retrieves system configuration settings with sensible fallbacks."""
        cost_str = SystemSetting.get("food_cost_per_kg", str(cls.DEFAULT_FOOD_COST_PER_KG))
        weight_str = SystemSetting.get("meal_weight_kg", str(cls.DEFAULT_MEAL_WEIGHT_KG))
        co2_str = SystemSetting.get("co2_factor", str(cls.DEFAULT_CO2_FACTOR))
        water_str = SystemSetting.get("water_factor", str(cls.DEFAULT_WATER_FACTOR))
        cutoff_str = SystemSetting.get("baseline_cutoff_date", cls.DEFAULT_BASELINE_CUTOFF)
        mode_str = SystemSetting.get("baseline_mode", "date_cutoff")

        try:
            food_cost = float(cost_str)
        except (ValueError, TypeError):
            food_cost = cls.DEFAULT_FOOD_COST_PER_KG

        try:
            meal_weight = float(weight_str)
        except (ValueError, TypeError):
            meal_weight = cls.DEFAULT_MEAL_WEIGHT_KG

        try:
            co2_factor = float(co2_str)
        except (ValueError, TypeError):
            co2_factor = cls.DEFAULT_CO2_FACTOR

        try:
            water_factor = float(water_str)
        except (ValueError, TypeError):
            water_factor = cls.DEFAULT_WATER_FACTOR

        return {
            "food_cost_per_kg": food_cost,
            "meal_weight_kg": meal_weight,
            "co2_factor": co2_factor,
            "water_factor": water_factor,
            "baseline_cutoff_date": cutoff_str,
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

        if "meal_weight_kg" in data:
            try:
                val = float(data["meal_weight_kg"])
                if val > 0:
                    SystemSetting.set("meal_weight_kg", f"{val:.3f}", "Average weight of 1 meal portion in kg")
            except (ValueError, TypeError):
                pass

        if "baseline_cutoff_date" in data:
            cutoff = str(data["baseline_cutoff_date"]).strip()
            # Validate format YYYY-MM-DD
            try:
                datetime.strptime(cutoff, "%Y-%m-%d")
                SystemSetting.set("baseline_cutoff_date", cutoff, "Cutoff date separating baseline manual period from system period")
            except ValueError:
                pass

        if "baseline_mode" in data:
            mode = str(data["baseline_mode"]).strip()
            if mode in ["date_cutoff", "ai_assisted", "manual_rate"]:
                SystemSetting.set("baseline_mode", mode, "Baseline calculation mode")

        return cls.get_settings()

    @classmethod
    def get_baseline_records_query(cls, cutoff_date_str: str, mode: str = "date_cutoff"):
        """Returns SQLAlchemy query for completed baseline records."""
        base_query = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))
        if mode == "ai_assisted":
            return base_query.filter(MessRecord.predicted_meals.is_(None))
        else:
            try:
                cutoff_dt = datetime.strptime(cutoff_date_str, "%Y-%m-%d").date()
                return base_query.filter(MessRecord.record_date < cutoff_dt)
            except ValueError:
                return base_query.filter(MessRecord.predicted_meals.is_(None))

    @classmethod
    def get_current_records_query(cls, cutoff_date_str: str, mode: str = "date_cutoff",
                                   start_date: Optional[date] = None, end_date: Optional[date] = None):
        """Returns SQLAlchemy query for completed implementation period records."""
        curr_query = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))

        if start_date and end_date:
            curr_query = curr_query.filter(MessRecord.record_date >= start_date, MessRecord.record_date <= end_date)
        elif mode == "ai_assisted":
            curr_query = curr_query.filter(MessRecord.predicted_meals.isnot(None))
        else:
            try:
                cutoff_dt = datetime.strptime(cutoff_date_str, "%Y-%m-%d").date()
                curr_query = curr_query.filter(MessRecord.record_date >= cutoff_dt)
            except ValueError:
                curr_query = curr_query.filter(MessRecord.predicted_meals.isnot(None))

        return curr_query

    @classmethod
    def calculate_summary(cls, start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> Dict[str, Any]:
        """
        Calculates all key food waste reduction metrics, monetary savings,
        environmental benefits, and comparative percentages from real database records.
        """
        settings = cls.get_settings()
        cost_per_kg = settings["food_cost_per_kg"]
        meal_weight_kg = settings["meal_weight_kg"]
        co2_factor = settings["co2_factor"]
        water_factor = settings["water_factor"]
        cutoff_str = settings["baseline_cutoff_date"]
        mode = settings["baseline_mode"]

        # Parse custom date filters if provided
        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass

        # 1. Fetch Baseline Metrics
        baseline_query = cls.get_baseline_records_query(cutoff_str, mode)
        baseline_records = baseline_query.all()
        baseline_count = len(baseline_records)

        if baseline_count > 0:
            baseline_prep = sum(r.prepared_meals for r in baseline_records)
            baseline_consumed = sum(r.consumed_meals for r in baseline_records if r.consumed_meals is not None)
            baseline_waste_meals = sum(r.wasted_meals for r in baseline_records if r.wasted_meals is not None)
            baseline_unique_dates = len(set(r.record_date for r in baseline_records))
            baseline_waste_rate = (baseline_waste_meals / baseline_prep) if baseline_prep > 0 else 0.0
            baseline_waste_pct = round(baseline_waste_rate * 100, 2)
            baseline_waste_kg = round(baseline_waste_meals * meal_weight_kg, 1)
            baseline_daily_waste_meals = round(baseline_waste_meals / max(1, baseline_unique_dates), 1)
            baseline_daily_waste_kg = round(baseline_waste_kg / max(1, baseline_unique_dates), 1)
            baseline_available = True
        else:
            baseline_prep = 0
            baseline_consumed = 0
            baseline_waste_meals = 0
            baseline_unique_dates = 0
            baseline_waste_rate = 0.25  # Fallback 25% conservative baseline estimate if no historical records exist
            baseline_waste_pct = 25.0
            baseline_waste_kg = 0.0
            baseline_daily_waste_meals = 0.0
            baseline_daily_waste_kg = 0.0
            baseline_available = False

        # 2. Fetch Current Implementation Metrics
        current_query = cls.get_current_records_query(cutoff_str, mode, start_date, end_date)
        current_records = current_query.order_by(MessRecord.record_date.asc(), MessRecord.id.asc()).all()
        current_count = len(current_records)

        if current_count > 0:
            current_prep = sum(r.prepared_meals for r in current_records)
            current_consumed = sum(r.consumed_meals for r in current_records if r.consumed_meals is not None)
            current_waste_meals = sum(r.wasted_meals for r in current_records if r.wasted_meals is not None)
            current_unique_dates = len(set(r.record_date for r in current_records))
            current_waste_rate = (current_waste_meals / current_prep) if current_prep > 0 else 0.0
            current_waste_pct = round(current_waste_rate * 100, 2)
            current_waste_kg = round(current_waste_meals * meal_weight_kg, 1)
            current_daily_waste_meals = round(current_waste_meals / max(1, current_unique_dates), 1)
            current_daily_waste_kg = round(current_waste_kg / max(1, current_unique_dates), 1)
        else:
            current_prep = 0
            current_consumed = 0
            current_waste_meals = 0
            current_unique_dates = 0
            current_waste_rate = 0.0
            current_waste_pct = 0.0
            current_waste_kg = 0.0
            current_daily_waste_meals = 0.0
            current_daily_waste_kg = 0.0

        # 3. Core Reduction Calculations (Formula: ((Baseline - Current) / Baseline) * 100)
        # Evaluated on equivalent operational volume:
        expected_waste_at_baseline_rate_meals = round(current_prep * baseline_waste_rate, 1)
        expected_waste_at_baseline_rate_kg = round(expected_waste_at_baseline_rate_meals * meal_weight_kg, 1)

        if expected_waste_at_baseline_rate_meals > 0:
            # Standard percentage reduction formula
            reduction_percentage = round(
                ((expected_waste_at_baseline_rate_meals - current_waste_meals) / expected_waste_at_baseline_rate_meals) * 100,
                1
            )
            # Ensure reduction doesn't exceed 100%
            reduction_percentage = min(100.0, reduction_percentage)
            meals_saved = max(0, int(round(expected_waste_at_baseline_rate_meals - current_waste_meals)))
            food_saved_kg = round(meals_saved * meal_weight_kg, 1)
        else:
            reduction_percentage = 0.0
            meals_saved = 0
            food_saved_kg = 0.0

        # 4. Daily, Weekly, and Monthly Reduction Metrics
        days_factor = max(1, current_unique_dates)
        daily_reduction_meals = round(meals_saved / days_factor, 1) if meals_saved > 0 else 0.0
        daily_reduction_kg = round(food_saved_kg / days_factor, 1) if food_saved_kg > 0 else 0.0

        weekly_reduction_meals = int(round(daily_reduction_meals * 7))
        weekly_reduction_kg = round(daily_reduction_kg * 7, 1)

        monthly_reduction_meals = int(round(daily_reduction_meals * 30))
        monthly_reduction_kg = round(daily_reduction_kg * 30, 1)

        # 5. Cost Savings Calculator (Monetary Value in INR ₹)
        total_money_saved = round(food_saved_kg * cost_per_kg, 2)
        daily_money_saved = round(daily_reduction_kg * cost_per_kg, 2)
        weekly_money_saved = round(weekly_reduction_kg * cost_per_kg, 2)
        monthly_money_saved = round(monthly_reduction_kg * cost_per_kg, 2)
        annual_projected_savings = round(daily_money_saved * 365, 2)

        # 6. Environmental Impact Metrics
        co2_prevented_kg = round(food_saved_kg * co2_factor, 1)
        water_conserved_liters = round(food_saved_kg * water_factor, 0)
        landfill_diverted_kg = food_saved_kg

        # 7. Overall System Activity Totals (All Records)
        all_records = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None)).all()
        grand_total_prep = sum(r.prepared_meals for r in all_records)
        grand_total_consumed = sum(r.consumed_meals for r in all_records if r.consumed_meals is not None)
        grand_total_waste = sum(r.wasted_meals for r in all_records if r.wasted_meals is not None)
        grand_waste_pct = round((grand_total_waste / grand_total_prep) * 100, 2) if grand_total_prep > 0 else 0.0

        return {
            # Top 5 KPI Cards
            "reduction_percentage": reduction_percentage,
            "total_food_saved_kg": food_saved_kg,
            "total_waste_generated_kg": current_waste_kg,
            "total_money_saved": total_money_saved,
            "meals_saved": meals_saved,

            # Timeframe Breakdown Reductions
            "daily_reduction_kg": daily_reduction_kg,
            "daily_reduction_meals": daily_reduction_meals,
            "weekly_reduction_kg": weekly_reduction_kg,
            "weekly_reduction_meals": weekly_reduction_meals,
            "monthly_reduction_kg": monthly_reduction_kg,
            "monthly_reduction_meals": monthly_reduction_meals,

            # Cost Savings Breakdown (₹)
            "cost_per_kg": cost_per_kg,
            "meal_weight_kg": meal_weight_kg,
            "daily_money_saved": daily_money_saved,
            "weekly_money_saved": weekly_money_saved,
            "monthly_money_saved": monthly_money_saved,
            "annual_projected_savings": annual_projected_savings,

            # Environmental Impact
            "co2_prevented_kg": co2_prevented_kg,
            "water_conserved_liters": water_conserved_liters,
            "landfill_diverted_kg": landfill_diverted_kg,
            "co2_factor": co2_factor,
            "water_factor": water_factor,

            # Baseline Details
            "baseline": {
                "available": baseline_available,
                "cutoff_date": cutoff_str,
                "mode": mode,
                "record_count": baseline_count,
                "unique_days": baseline_unique_dates,
                "prepared_meals": baseline_prep,
                "consumed_meals": baseline_consumed,
                "wasted_meals": baseline_waste_meals,
                "waste_kg": baseline_waste_kg,
                "waste_percentage": baseline_waste_pct,
                "daily_avg_waste_meals": baseline_daily_waste_meals,
                "daily_avg_waste_kg": baseline_daily_waste_kg,
            },

            # Current Period Details
            "current": {
                "record_count": current_count,
                "unique_days": current_unique_dates,
                "prepared_meals": current_prep,
                "consumed_meals": current_consumed,
                "wasted_meals": current_waste_meals,
                "waste_kg": current_waste_kg,
                "waste_percentage": current_waste_pct,
                "daily_avg_waste_meals": current_daily_waste_meals,
                "daily_avg_waste_kg": current_daily_waste_kg,
                "expected_waste_meals": expected_waste_at_baseline_rate_meals,
                "expected_waste_kg": expected_waste_at_baseline_rate_kg,
            },

            # Grand Totals
            "all_time": {
                "total_records": len(all_records),
                "total_prepared": grand_total_prep,
                "total_consumed": grand_total_consumed,
                "total_wasted": grand_total_waste,
                "waste_percentage": grand_waste_pct,
            }
        }

    @classmethod
    def get_charts_data(cls, start_date_str: Optional[str] = None, end_date_str: Optional[str] = None) -> Dict[str, Any]:
        """
        Generates structured dataset objects for all Chart.js visualizations
        on the Impact section and Analytics page. Supports optional date range filtering.
        """
        settings = cls.get_settings()
        cutoff_str = settings["baseline_cutoff_date"]
        mode = settings["baseline_mode"]
        meal_weight_kg = settings["meal_weight_kg"]

        start_date = None
        end_date = None
        if start_date_str:
            try:
                start_date = datetime.strptime(start_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass
        if end_date_str:
            try:
                end_date = datetime.strptime(end_date_str, "%Y-%m-%d").date()
            except ValueError:
                pass

        # -------------------------------------------------------------
        # CHART 1: Baseline vs Current Food Waste Comparison
        # -------------------------------------------------------------
        # Session-wise comparison: Breakfast, Lunch, Dinner
        sessions = ["Breakfast", "Lunch", "Dinner"]
        baseline_session_rates = []
        current_session_rates = []
        baseline_session_kg = []
        current_session_kg = []

        baseline_q = cls.get_baseline_records_query(cutoff_str, mode)
        current_q = cls.get_current_records_query(cutoff_str, mode, start_date, end_date)

        b_records = baseline_q.all()
        c_records = current_q.all()

        for s in sessions:
            # Baseline for session
            b_sess = [r for r in b_records if r.meal_type.lower() == s.lower()]
            if b_sess:
                b_prep = sum(r.prepared_meals for r in b_sess)
                b_waste = sum(r.wasted_meals for r in b_sess if r.wasted_meals is not None)
                rate = round((b_waste / b_prep) * 100, 1) if b_prep > 0 else 0.0
                kg = round(b_waste * meal_weight_kg / max(1, len(set(r.record_date for r in b_sess))), 1)
            else:
                rate = 25.0
                kg = 30.0
            baseline_session_rates.append(rate)
            baseline_session_kg.append(kg)

            # Current for session
            c_sess = [r for r in c_records if r.meal_type.lower() == s.lower()]
            if c_sess:
                c_prep = sum(r.prepared_meals for r in c_sess)
                c_waste = sum(r.wasted_meals for r in c_sess if r.wasted_meals is not None)
                rate = round((c_waste / c_prep) * 100, 1) if c_prep > 0 else 0.0
                kg = round(c_waste * meal_weight_kg / max(1, len(set(r.record_date for r in c_sess))), 1)
            else:
                rate = 0.0
                kg = 0.0
            current_session_rates.append(rate)
            current_session_kg.append(kg)

        chart1_baseline_vs_current = {
            "labels": sessions,
            "baseline_rates": baseline_session_rates,
            "current_rates": current_session_rates,
            "baseline_daily_kg": baseline_session_kg,
            "current_daily_kg": current_session_kg,
        }

        # -------------------------------------------------------------
        # CHART 2: Weekly Food Waste Reduction Trend (Recent 8-12 weeks)
        # -------------------------------------------------------------
        # Aggregate records by calendar week (Monday to Sunday)
        completed_query = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))
        if start_date and end_date:
            completed_query = completed_query.filter(
                MessRecord.record_date >= start_date,
                MessRecord.record_date <= end_date
            )
        all_completed = completed_query.order_by(MessRecord.record_date.asc()).all()
        if not all_completed:
            all_completed = (
                MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))
                .order_by(MessRecord.record_date.asc())
                .all()
            )

        # Baseline waste rate for reference
        b_prep_total = sum(r.prepared_meals for r in b_records) if b_records else 0
        b_waste_total = sum(r.wasted_meals for r in b_records if r.wasted_meals is not None) if b_records else 0
        b_rate = (b_waste_total / b_prep_total) if b_prep_total > 0 else 0.25

        weekly_buckets: Dict[str, Dict[str, Any]] = {}
        for r in all_completed:
            # ISO year and week
            yr, wk, _ = r.record_date.isocalendar()
            week_key = f"{yr}-W{wk:02d}"
            if week_key not in weekly_buckets:
                weekly_buckets[week_key] = {
                    "label": f"Wk {wk}",
                    "date_start": r.record_date,
                    "prep": 0,
                    "consumed": 0,
                    "waste": 0,
                    "is_current": (r.record_date >= datetime.strptime(cutoff_str, "%Y-%m-%d").date())
                    if cutoff_str else (r.predicted_meals is not None)
                }
            weekly_buckets[week_key]["prep"] += r.prepared_meals
            weekly_buckets[week_key]["consumed"] += (r.consumed_meals or 0)
            weekly_buckets[week_key]["waste"] += (r.wasted_meals or 0)

        # Take the most recent 10 weeks
        sorted_weeks = sorted(weekly_buckets.keys())[-10:]
        week_labels = []
        week_actual_waste_kg = []
        week_expected_baseline_kg = []
        week_saved_kg = []
        week_reduction_pcts = []

        for wk_key in sorted_weeks:
            b = weekly_buckets[wk_key]
            prep = b["prep"]
            act_waste = b["waste"]
            exp_waste = round(prep * b_rate, 1)
            saved = max(0, int(round(exp_waste - act_waste)))

            act_kg = round(act_waste * meal_weight_kg, 1)
            exp_kg = round(exp_waste * meal_weight_kg, 1)
            saved_kg = round(saved * meal_weight_kg, 1)

            if exp_waste > 0:
                pct = round(((exp_waste - act_waste) / exp_waste) * 100, 1)
            else:
                pct = 0.0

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

        # -------------------------------------------------------------
        # CHART 3: Monthly Reduction Percentage & Waste Rate Trend
        # -------------------------------------------------------------
        monthly_buckets: Dict[str, Dict[str, Any]] = {}
        for r in all_completed:
            m_key = r.record_date.strftime("%Y-%m")
            m_label = r.record_date.strftime("%b %y")
            if m_key not in monthly_buckets:
                monthly_buckets[m_key] = {
                    "label": m_label,
                    "prep": 0,
                    "consumed": 0,
                    "waste": 0,
                }
            monthly_buckets[m_key]["prep"] += r.prepared_meals
            monthly_buckets[m_key]["consumed"] += (r.consumed_meals or 0)
            monthly_buckets[m_key]["waste"] += (r.wasted_meals or 0)

        month_keys = sorted(monthly_buckets.keys())[-6:]
        month_labels = []
        month_waste_rates = []
        month_reduction_pcts = []

        for mk in month_keys:
            m = monthly_buckets[mk]
            prep = m["prep"]
            waste = m["waste"]
            rate = round((waste / prep) * 100, 1) if prep > 0 else 0.0
            # Reduction against baseline rate
            if b_rate > 0:
                red = round(((b_rate - (waste / prep)) / b_rate) * 100, 1) if prep > 0 else 0.0
            else:
                red = 0.0

            month_labels.append(m["label"])
            month_waste_rates.append(rate)
            month_reduction_pcts.append(red)

        chart3_monthly_reduction = {
            "labels": month_labels,
            "waste_rates": month_waste_rates,
            "reduction_percentages": month_reduction_pcts,
            "baseline_target_rate": round(b_rate * 100, 1),
        }

        # -------------------------------------------------------------
        # CHART 4: Actual vs Predicted Demand and Surplus Prevention
        # -------------------------------------------------------------
        # Fetch latest completed records that have predictions (or latest 14 records)
        pred_query = MessRecord.query.filter(
            MessRecord.consumed_meals.isnot(None),
            MessRecord.predicted_meals.isnot(None)
        )
        if start_date and end_date:
            pred_query = pred_query.filter(
                MessRecord.record_date >= start_date,
                MessRecord.record_date <= end_date
            )
        recent_pred_records = (
            pred_query
            .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
            .limit(12)
            .all()
        )

        # If fewer than 4 with predictions, supplement with recent records
        if len(recent_pred_records) < 4:
            fallback_query = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None))
            if start_date and end_date:
                fallback_query = fallback_query.filter(
                    MessRecord.record_date >= start_date,
                    MessRecord.record_date <= end_date
                )
            recent_pred_records = (
                fallback_query
                .order_by(MessRecord.record_date.desc(), MessRecord.id.desc())
                .limit(12)
                .all()
            )

        recent_pred_records = list(reversed(recent_pred_records))
        pred_labels = [f"{r.record_date.strftime('%d %b')} ({r.meal_type[:1]})" for r in recent_pred_records]
        actual_consumed = [r.consumed_meals for r in recent_pred_records]
        ai_predicted = [r.predicted_meals if r.predicted_meals is not None else r.attendance for r in recent_pred_records]
        prepared_counts = [r.prepared_meals for r in recent_pred_records]
        wasted_counts = [r.wasted_meals for r in recent_pred_records]

        chart4_actual_vs_predicted = {
            "labels": pred_labels,
            "actual_consumed": actual_consumed,
            "ai_predicted": ai_predicted,
            "prepared_meals": prepared_counts,
            "wasted_meals": wasted_counts,
        }

        return {
            "baseline_vs_current": chart1_baseline_vs_current,
            "weekly_reduction": chart2_weekly_reduction,
            "monthly_reduction": chart3_monthly_reduction,
            "actual_vs_predicted": chart4_actual_vs_predicted,
        }

    @classmethod
    def get_insights(cls) -> Dict[str, Any]:
        """
        Analyzes historical data to discover actionable kitchen insights:
        - Meal session waste breakdown
        - Highest wastage days of week
        - Most wasted food menus
        - AI prediction accuracy & overproduction reduction
        """
        all_completed = MessRecord.query.filter(MessRecord.consumed_meals.isnot(None)).all()
        if not all_completed:
            return {
                "highest_waste_meal": "No data",
                "highest_waste_day": "No data",
                "top_wasted_menus": [],
                "prediction_impact_note": "Awaiting kitchen logging data."
            }

        # 1. Meal session with highest waste
        session_waste: Dict[str, int] = {}
        session_prep: Dict[str, int] = {}
        for r in all_completed:
            session_waste[r.meal_type] = session_waste.get(r.meal_type, 0) + (r.wasted_meals or 0)
            session_prep[r.meal_type] = session_prep.get(r.meal_type, 0) + r.prepared_meals

        highest_session = max(session_waste.items(), key=lambda x: x[1])[0] if session_waste else "Lunch"
        sess_waste_val = session_waste.get(highest_session, 0)
        total_w = sum(session_waste.values())
        sess_pct_of_total = round((sess_waste_val / total_w) * 100, 1) if total_w > 0 else 0.0

        # 2. Day of week with highest waste
        day_waste: Dict[str, int] = {}
        day_prep: Dict[str, int] = {}
        for r in all_completed:
            day_waste[r.day_of_week] = day_waste.get(r.day_of_week, 0) + (r.wasted_meals or 0)
            day_prep[r.day_of_week] = day_prep.get(r.day_of_week, 0) + r.prepared_meals

        highest_day = max(day_waste.items(), key=lambda x: x[1])[0] if day_waste else "Friday"
        day_rate = round((day_waste.get(highest_day, 0) / day_prep.get(highest_day, 1)) * 100, 1)

        # 3. Top wasted menus
        menu_stats = (
            db.session.query(
                MessRecord.menu_name,
                func.sum(MessRecord.wasted_meals).label("total_waste"),
                func.avg(MessRecord.waste_percentage).label("avg_waste_pct"),
                func.count(MessRecord.id).label("occurrences")
            )
            .filter(MessRecord.consumed_meals.isnot(None))
            .group_by(MessRecord.menu_name)
            .order_by(func.sum(MessRecord.wasted_meals).desc())
            .limit(5)
            .all()
        )

        top_menus = [
            {
                "menu_name": m[0],
                "total_waste_meals": int(m[1] or 0),
                "avg_waste_pct": round(float(m[2] or 0.0), 1),
                "occurrences": m[3]
            }
            for m in menu_stats
        ]

        # 4. AI Prediction Impact Analysis
        with_pred = [r for r in all_completed if r.predicted_meals is not None]
        without_pred = [r for r in all_completed if r.predicted_meals is None]

        prep_with = sum(r.prepared_meals for r in with_pred)
        prep_without = sum(r.prepared_meals for r in without_pred)

        if with_pred and without_pred and prep_with > 0 and prep_without > 0:
            pred_waste_pct = round(sum(r.wasted_meals or 0 for r in with_pred) / prep_with * 100, 1)
            no_pred_waste_pct = round(sum(r.wasted_meals or 0 for r in without_pred) / prep_without * 100, 1)
            efficiency_gain = round(((no_pred_waste_pct - pred_waste_pct) / no_pred_waste_pct) * 100, 1) if no_pred_waste_pct > 0 else 0.0
            pred_impact_note = (
                f"Meals prepared using AI Demand Forecasting exhibit an average waste rate of {pred_waste_pct}%, "
                f"compared to {no_pred_waste_pct}% for manually planned meals ({efficiency_gain}% efficiency improvement)."
            )
        elif with_pred and prep_with > 0:
            pred_waste_pct = round(sum(r.wasted_meals or 0 for r in with_pred) / prep_with * 100, 1)
            pred_impact_note = f"AI-assisted meal sessions maintain a disciplined {pred_waste_pct}% average waste rate."
        else:
            pred_impact_note = "Using AI demand prediction eliminates overproduction buffers by estimating student turnout accurately."

        return {
            "highest_waste_meal": highest_session,
            "highest_waste_meal_share": sess_pct_of_total,
            "highest_waste_day": highest_day,
            "highest_waste_day_rate": day_rate,
            "top_wasted_menus": top_menus,
            "prediction_impact_note": pred_impact_note,
        }
