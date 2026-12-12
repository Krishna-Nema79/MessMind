# MessMind — Daily Mess Meal Logging & Weight-Based Food Waste Tracking System

> **A Practical Web Portal for 35-Student Hostel Mess Management**  
> *Tracks daily food prepared, food served, and actual leftover food waste directly in **kilograms (kg)** across Breakfast, Lunch, Snacks, and Dinner.*

---

## Why Weight-Based Measurement (kg) Instead of Meal Counts?

Earlier approaches that counted "meals prepared minus students who ate" fail to capture real kitchen food waste accurately:
1. **Students Eat Different Portions:** One student may take a small serving while another takes more; counting heads does not reflect how much food was actually left behind.
2. **Partial & Plate Leftovers Are Invisible:** A student counted as "served" may still leave rice, curry, or rotis uneaten on their plate or in serving vessels.
3. **No Guesswork Required:** Multiplying skipped meal counts by an assumed plate weight introduces estimation error.

With **direct weight-based measurement**:

$$\text{Food Waste (kg)} = \text{Actual Measured Leftover Food Weight (kg)}$$

Kitchen staff weigh actual leftover food in **kilograms (kg)** (supporting decimals like `2.50 kg` or `0.75 kg`), giving hostel wardens and mess supervisors exact, trustworthy waste figures.

---

## Key Features

| Page | URL Route | Description |
|:---|:---|:---|
| **Dashboard** | `/dashboard` or `/` | Core weight KPIs (**Total Food Prepared kg**, **Total Food Served kg**, **Total Food Waste kg**, **Avg Waste per Meal kg**, **Average Waste Rate %**), Today / Latest Service Day snapshot, 4-session **Meal-Wise Overview**, Recent Logs, Impact Overview, and 3-tab Chart.js graphs. |
| **Daily Entry** | `/entry` | Beginner-friendly form for Date, Meal Session (**Breakfast, Lunch, Snacks, Dinner**), Menu, **Food Prepared (kg)**, optional **Food Served (kg)**, optional **Actual Leftover / Waste Food (kg)** (leave blank for ongoing meals), and Notes. Includes decimal support, negative-weight checks, duplicate-session redirect to Edit, and live waste `%` preview. |
| **Past Records** | `/records` | Filterable history (date range, meal session including **Snacks**, menu search), 20-record pagination, filtered waste summary in kg, **Edit** (`/records/edit/<id>`), **Delete**, and **CSV Export**. |
| **Waste Analytics** | `/analytics` | Date-range filterable Before-vs-After baseline comparison in kg, Cost Savings Calculator (₹/kg), Environmental Impact ($\text{CO}_2\text{e}$ and water), highest-waste meal/day/menu insights, and 3 interactive Chart.js charts. |
| **Surplus Advisory** | `/surplus` | Automatically flags meal batches with **$\ge 2.5\text{ kg}$** leftover food for mandatory human safety verification (temperature, aroma, storage time) before handover to listed NGOs/staff. |
| **Audit Report** | `/impact-report` | Clean print/PDF executive audit report with sign-off blocks and downloadable Impact CSV (`/api/export-impact-report`). |
| **Health Endpoint** | `/api/health` | JSON diagnostics reporting DB connection status, masked URI, measurement unit (`kg`), and record counts. |

---

## Sample / Synthetic 35-Student Dataset

- **Dataset Scope:** Represents a college hostel mess with **35 resident students** across all **4 daily meal sessions** (**Breakfast, Lunch, Snacks, Dinner**).
- **Files:** [data/raw/synthetic_mess_data.csv](file:///c:/Users/LOQ/Desktop/IDT%203rd%20sem/data/raw/synthetic_mess_data.csv) and [data/processed/cleaned_mess_data.csv](file:///c:/Users/LOQ/Desktop/IDT%203rd%20sem/data/processed/cleaned_mess_data.csv) (generated deterministically by [database/seed_data.py](file:///c:/Users/LOQ/Desktop/IDT%203rd%20sem/database/seed_data.py)).
- **Volume Seeded:** `240` sample records spanning `60` days (`2026-09-25` to `2026-11-23`), with `148` baseline logs prior to `2026-11-01` and `92` tracking-period logs on/after `2026-11-01`.
- **Transparency Notice:** All preloaded records are clearly labeled **`Sample/Synthetic Data`** for project demonstration and testing—they are **not** real-world hostel survey results.

---

## Tech Stack

- **Backend:** Python 3.14, Flask 3.1, SQLAlchemy / Flask-SQLAlchemy, Flask-Migrate
- **Database:** SQLite (`database/food_waste.db`) primary local storage + optional MySQL (`PyMySQL`) configuration
- **Frontend:** Semantic HTML5, CSS3, Vanilla JavaScript, Chart.js 4.4
- **Testing:** Pytest (`39` automated tests passing)

---

## Quick Start

```powershell
# 1. Activate virtual environment
.\venv\Scripts\Activate.ps1

# 2. Initialize / reset sample 35-student kg database
.\venv\Scripts\python.exe database\init_db.py --reset

# 3. Run automated test suite
.\venv\Scripts\python.exe -m pytest -v

# 4. Start web server (http://127.0.0.1:5000)
.\venv\Scripts\python.exe run.py
```

Or double-click [start_app.bat](file:///c:/Users/LOQ/Desktop/IDT%203rd%20sem/start_app.bat) on Windows.
