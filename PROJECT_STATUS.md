# Project Status: MessMind — Weight-Based (kg) Daily Mess Meal Logging & Waste Tracking

**Updated:** 12 December 2026  
**Active Scope:** 35-Student Hostel Mess (Breakfast, Lunch, Snacks, Dinner)  
**Measurement Unit:** Kilograms (`kg`)  

---

## Summary of Current Implementation

MessMind has been completely updated from meal-count-based tracking and legacy 500-student synthetic data to **direct weight-based (kg) measurement** tailored for a **35-resident hostel mess**.

### Why Weight-Based (kg) Tracking Replaces Meal Counts
1. Individual students consume varying quantities, so meal headcounts do not measure actual unconsumed food.
2. Kitchen pot leftovers and plate waste cannot be captured reliably by counting skipped meals.
3. Direct weighing (`food_waste_kg = actual measured leftover food weight in kg`) eliminates artificial per-plate conversion assumptions (`0.45 kg/plate`) and gives kitchen staff exact operational metrics.

---

## Implemented Changes

| Component | Status | Details |
|:---|:---:|:---|
| **Sample Dataset (35 Students)** | ✅ Complete | `240` deterministic **Sample/Synthetic Data** records across `60` days (`Breakfast`, `Lunch`, `Snacks`, `Dinner`) representing `35` residents with realistic kg ranges. |
| **Database Schema & Models** | ✅ Complete | Replaced count columns (`prepared_meals`, `consumed_meals`, `wasted_meals`) with `food_prepared_kg`, optional `food_served_kg`, `food_waste_kg`, `waste_percentage`, and `resident_students=35`; updated `SurplusAdvisory.surplus_kg` with `>= 2.5 kg` threshold; removed legacy `PredictionLog` & `ml_engine/`. |
| **Impact & Analytics Service** | ✅ Complete | Updated `ImpactTracker` to calculate totals, average waste per meal (kg), baseline-vs-current reduction %, INR cost savings, environmental estimates, 4-session charts, and menu/weekday insights directly in kg. |
| **UI Templates & Chart.js** | ✅ Complete | Updated Dashboard, Daily Entry, Edit Entry, Records, Analytics, Surplus Advisory, and Printable Audit Report with decimal kg inputs (`step="0.01"`), non-negative checks, `Snacks` support, and kg charts. |
| **CSV Exports** | ✅ Complete | `/api/export-csv` and `/api/export-impact-report` export kg columns (`Food Prepared (kg)`, `Food Served (kg)`, `Actual Food Waste (kg)`, `Avg Waste per Meal`). |
| **SQLite Live DB** | ✅ Rebuilt | Fresh `database/food_waste.db` seeded with `240` records (`35` residents, `2,932.38 kg` total prepared, `491.09 kg` total waste, `2.05 kg` overall avg waste/meal) and `15` surplus advisories. |

---

## Automated Verification Results (`pytest`)

Executed `.\venv\Scripts\python.exe -m pytest -v`:

```text
39 passed in 6.35s
```

- `tests/test_db.py`: **8 passed** (kg calculations, independence from served/headcounts, ongoing meal handling, surplus kg, cascade `SET NULL`, negative bounds, 35-student CSV integrity, URI masking)
- `tests/test_impact.py`: **12 passed** (settings CRUD, weighted kg reduction %, zero-baseline edge case, 4-session charts, kg insights, impact APIs, CSV audit export, UI rendering)
- `tests/test_routes.py`: **19 passed** (dashboard kg KPIs, decimal kg entry & `Snacks`, negative/over-limit validation, edit, delete, `/predict` redirect, filtering, surplus verification, chart JSON APIs, CSV export, `/api/health` clean status, MySQL failover governance, persistence, ongoing-to-completed workflow, CSRF, duplicates, pagination, custom errors)
