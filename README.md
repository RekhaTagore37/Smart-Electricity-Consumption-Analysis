# Smart Electricity Usage Analysis

Household electricity monitoring and forecasting web application — Batch 16, Department of Computer
Science and Engineering (guide: CH. Jyothi, Assistant Professor).

Users record monthly meter readings; the system forecasts next month's units with a hybrid
**MCEEMDAN – Shannon Entropy – LSTM** model, prices the forecast with a slab tariff, warns when
consumption approaches or exceeds the **200-unit** limit, and explains what drives consumption.

Base paper: F. Dewangan, M. Biswal, N. Kishor, *“A Methodology for Electricity Demand Forecasting Using a
Hybrid Approach,”* IEEE Access 13 (2025), DOI 10.1109/ACCESS.2025.3583740.

---

## Features

| Area | What it does |
|---|---|
| Readings | CRUD for monthly units, CSV/XLSX import (upsert), search, year/source filters, pagination, CSV export |
| Forecast | MCEEMDAN-SE-LSTM for ≥ 12 months of history, plain LSTM for 6–11 months; entropy table of selected IMFs |
| Bill estimate | Telescopic slab engine (band chosen by total units); Telangana LT-I domestic seeded, editable by admin |
| 200-unit warning | `safe` / `approaching` (≥ 90 % of limit) / `exceeded`; remaining units; alerts with read/unread |
| Insights | Change vs last month, unusual increase vs 3-month average, same month last year, top appliance, hours to cut |
| Appliances | kWh/month per appliance, share of total, category-specific saving tips |
| History | Every forecast stored; predicted vs actual chart; per-forecast detail; CSV export |
| Analytics | Monthly trend, month-of-year profile, seasonal, yearly + YoY, state/region ranking for uploaded datasets |
| Reports | Household PDF report, readings CSV, predictions CSV, cleaned dataset CSV (Power BI ready) |
| Admin | Dataset upload wizard (inspect → map columns → clean & import), preprocessing report, model training with live progress, evaluation dashboard, tariff editor, user management |
| Security | Password hashing, Flask-Login sessions, role-based access, CSRF on all forms and API calls, ownership checks on every household object, secure upload names, size limits, `.env` secrets |
| UX | Tailwind design system with light/dark themes, GSAP entrance/scroll animations, Lenis smooth scroll, three.js hero, spring modals, reduced-motion support, responsive mobile drawer navigation |

## Source of each requirement

| Source | Items |
|---|---|
| **Base paper** | MCEEMDAN equations (1)–(3); Shannon entropy (4) for IMF selection; keep lowest-entropy IMFs + residue; LSTM with 1 hidden layer, 100 units, Adam, MSE; 60/20/20 chronological split; R, MAE, MAPE, RMSE metrics; paper Case I (plain LSTM) as comparison |
| **Project PPT** | Input Year/Month/State/Units; preprocessing; monthly/seasonal/state-wise analysis; bill estimation; 200-unit warning and remaining units; predicted vs actual; prediction history; appliance insights; MAE/RMSE/R²; append new records; dashboards |
| **Your answers** | You supply the dataset CSV; full LSTM (TensorFlow); Telangana default tariff; Flask replaces Streamlit/Power BI/AWS |
| **Engineering decisions** | See [Implementation decisions](#implementation-decisions) |

## Technology stack

- **Backend:** Python 3.11, Flask 3, Flask-SQLAlchemy (SQLite), Flask-Login, Flask-WTF (CSRF)
- **ML:** TensorFlow/Keras 2.21 (LSTM), PyEMD (`EMD-signal`) for EMD sifting, NumPy, pandas
- **Frontend:** Jinja2, Tailwind CSS 3 (compiled), vanilla JS ES modules, GSAP + ScrollTrigger, Lenis, Chart.js, three.js
- **Reports:** ReportLab (PDF), CSV

Frontend libraries are vendored in `app/static/vendor/`, so the app runs offline. Only Google Fonts load
from the network, and system fonts are used if that fails.

## Architecture

```
Browser (Jinja pages + ES modules, GSAP/Lenis/Chart.js)
   │  fetch + X-CSRFToken
   ▼
Flask blueprints ── main · auth · pages · api · admin/admin_api
   │
   ▼
Services ── preprocessing · datasets · decomposition (MCEEMDAN, SE) · forecasting (LSTM)
            training_jobs (background thread) · predictions · billing · insights · analytics · reports
   │
   ▼
SQLite (SQLAlchemy models)          instance/models/run_<id>/*.keras
```

### Database

| Table | Purpose / key relations |
|---|---|
| `users` | accounts, role `user`/`admin`, active flag |
| `households` | → users; state, threshold, tariff plan |
| `meter_readings` | → households; unique (household, month) |
| `appliances` | → households; watts, qty, hours/day, days/month |
| `predictions` | → households, model_runs; predicted units, bill breakdown, alert level, insights, decomposition report |
| `alerts` | → households, predictions; level, read state |
| `datasets` / `dataset_records` | uploaded data and its cleaned monthly rows (region, month, units, imputed flag) |
| `model_runs` | params, status/progress/log, metrics for 4 models, loss history, test samples, entropy report, active flag |
| `tariff_plans` / `tariff_bands` / `tariff_slabs` | telescopic tariff definition |

## Setup

Requirements: Python 3.11 (3.10–3.12 work with TensorFlow 2.21) and, optionally, Node 18+ to rebuild the CSS.

```powershell
cd SmartElectricity
python -m venv .venv
.venv\Scripts\activate                  # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

copy .env.example .env                  # macOS/Linux: cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"   # paste into SECRET_KEY in .env

flask --app run.py create-admin         # prompts for name, email, password
python run.py                           # http://127.0.0.1:5000
```

The database (`instance/smart_electricity.db`) and the default Telangana tariff are created on first start.
There is no migration step.

Rebuild the CSS after editing templates or `input.css`:

```powershell
npm install
npm run build:css        # or: npm run watch:css
```

### Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `SECRET_KEY` | — (required) | session/CSRF signing key |
| `FLASK_ENV_NAME` | `development` | `development` or `production` |
| `DATABASE_URL` | SQLite in `instance/` | SQLAlchemy URL |
| `MAX_UPLOAD_MB` | `16` | upload size limit |
| `DEFAULT_THRESHOLD_UNITS` | `200` | default household limit |
| `WARNING_RATIO` | `0.9` | “approaching” when forecast ≥ limit × ratio |
| `SESSION_COOKIE_SECURE` | `false` | set `true` behind HTTPS |

## Usage

1. **Admin → Datasets → Upload dataset.** Choose your CSV/XLSX. The wizard detects the columns (Year, Month,
   State, Energy units — or a Date column) and shows a preview. Confirm, then review the preprocessing report:
   duplicates, invalid dates, negative values, interpolated months and IQR outliers.
2. **Admin → Model training → Start training.** Pick datasets and whether to include household readings.
   Progress and logs stream live. The first completed run becomes the production model. Any later run can be
   activated from the list.
3. **Users** add readings (or import a CSV), add appliances, then **Forecast → Generate forecast**.
4. Explore **Dashboard**, **History**, **Alerts**, **Analytics** and **Reports**.

### Dataset format

Long format, one row per region per period:

```
Year,Month,State,Energy units
2021,Jan,Telangana,182.4
2021,Feb,Telangana,175.0
```

- **Month** can be a name (`Jan`, `January`) or a number (`1`–`12`).
- A single **Date** column (e.g. `2021-01-15`) is also accepted.
- Daily or sub-monthly rows are summed to monthly totals.
- Duplicate rows for the same month are averaged.
- Gaps inside a region are linearly interpolated and flagged as imputed.
- Each series needs at least 17 consecutive months (`min_history` 12 + 5 targets) to be used for training.
- **Wide format** (one column per state) is not supported. Reshape it to long format first.

### Project dataset (Kaggle / POSOCO)

The training data is the Kaggle
[India's Electricity Consumption Dataset](https://www.kaggle.com/datasets/aryankhurana1701/state-wise-electricity-consumption-in-india),
built from POSOCO reports. It has daily consumption in Mega Units (MU) per state from 2013-01 to 2024-09, in
wide format (one column per state).

```powershell
python tools\prepare_posoco_dataset.py ..\Indias_Electricity_Consumption_Dataset.csv data\india_state_monthly_2013_2024.csv
flask --app run.py import-dataset data\india_state_monthly_2013_2024.csv --name "India state-wise monthly consumption 2013-2024 (POSOCO, MU)"
flask --app run.py train --dataset-id 1 --no-households
```

How the converter prepares the data:
- **Reshape:** wide format → long `Year, Month, State, Units`.
- **Drop non-state columns:** `Total Consumption` (all-India sum), `DVC` (a utility) and `Essar steel` (a single industrial consumer).
- **Monthly totals:** mean daily MU × days in month. This keeps months with missing days from being under-counted.
- **Short months:** months with fewer than 15 observed days are omitted. The importer then interpolates them and flags them as imputed.

Values are **state totals in MU, not household units**. The model is trained on per-series standardized data,
so it learns seasonal shape that transfers to a household's own readings. Bills and the 200-unit warning
always use the household's own data.

#### Results on this dataset

These are measured by the app on 823 held-out test months: the last 20 % of each of the 34 series, about
2022–2024. Units are MU per state-month.

| Run | Target | Model | MAE | RMSE | MAPE | R² |
|---|---|---|---|---|---|---|
| #2 (active) | change from last month | **MCEEMDAN-SE-LSTM** | **261.8** | **488.5** | **6.17 %** | **0.988** |
| #2 | change from last month | LSTM | 288.8 | 523.7 | 6.88 % | 0.986 |
| — | — | Naive (last month) | 326.1 | 609.1 | 7.69 % | 0.981 |
| — | — | Seasonal naive | 377.1 | 684.0 | 9.33 % | 0.976 |
| #1 | standardised level | MCEEMDAN-SE-LSTM | 418.5 | 757.7 | 9.73 % | 0.971 |
| #1 | standardised level | LSTM | 434.1 | 782.4 | 9.73 % | 0.969 |

- **Run #1 lost to the naive baseline.** It predicted the standardised level. State consumption grew strongly
  from 2013 to 2024, so test-period values fell outside the training range.
- **Run #2 fixed this.** It predicts the change from the last month, with inputs measured relative to that
  month (`target_mode = difference`, now the default).
- **Run #2 beats every baseline,** and the hybrid beats the plain LSTM, which is consistent with the paper's
  claim. Results vary slightly between runs because of training randomness.

`electricity_bill_dataset.csv` (also from Kaggle) is **not used**. Its `ElectricityBill` column is exactly
`MonthlyHours × TariffRate` on every row, so it is not measured consumption. It also has no household
identifier and no year, so there is no time series to forecast.

## Implementation decisions

These are engineering choices, not claims from the paper:

1. **Monthly granularity.** The paper forecasts hourly grid load in MW. This system forecasts monthly household
   units to match the PPT input and the billing cycle.
2. **No weather inputs.** The PPT dataset has no temperature, humidity or rainfall. Month-of-year sine/cosine
   features stand in for the paper's temporal/social variables.
3. **MCEEMDAN.** Implemented directly from the paper's equations (1)–(3), with PyEMD providing the EMD sifting.
   Noise amplitude follows the adaptive rule `σ0 = ε·std(x)/std(U1(G))`, `σk = ε·std(rk)` with ε = 0.2.
4. **Shannon entropy** is computed on the normalized histogram of each component (eq. 4). The 2 lowest-entropy
   IMFs plus the residue are kept, matching the paper's three selected components.
5. **Leakage-free (causal) decomposition.** Each sample decomposes only the months *before* its target month,
   within a 36-month lookback. The paper decomposes the whole series, which leaks future information into the
   features.
6. **One global model** across all region and household series. Each series is standardized by its own
   training mean/std. This lets a model trained on state-level data be applied to a household's own history.
7. **Baselines reported with every run:** plain LSTM (paper Case I), last-month persistence, and
   same-month-last-year. They show whether the hybrid actually helps on *your* data.
8. **Early stopping** (patience 30, max 300 epochs) instead of the paper's fixed 1000–10000 epochs.
9. **Seasons** for analytics: Summer Mar–Jun, Monsoon Jul–Oct, Winter Nov–Feb.
10. **Tariff seed.** Energy rates are from the TSERC FY2022-23 LT-I domestic order. Customer charges and duty
    are seeded as 0 because they were not verified. **An admin must verify and complete the tariff.**
11. **Stack.** Flask/SQLite and in-app charts replace Streamlit, Power BI and AWS. Cleaned datasets export as
    CSV for Power BI.

**No results are fabricated.** The paper's accuracy figures are not shown as this system's performance. Every
metric in the app is computed on held-out test months of the data you upload.

## API reference

All JSON endpoints require a signed-in session and the `X-CSRFToken` header on state-changing requests.
Errors return `{"ok": false, "error": "...", "field": "..."}` with status 4xx/5xx.

| Method | Path | Description |
|---|---|---|
| GET | `/api/dashboard` | dashboard view model |
| GET, POST | `/api/readings` | list (`q`, `year`, `source`, `sort`, `page`, `per_page`) / create `{period: "YYYY-MM", units, note}` |
| PUT, DELETE | `/api/readings/<id>` | update / delete |
| POST | `/api/readings/import` | multipart `file` (csv/xlsx) |
| GET, POST | `/api/appliances` | list (`q`, `category`) / create |
| PUT, DELETE | `/api/appliances/<id>` | update / delete |
| POST | `/api/forecast` | forecast next month for the active household |
| GET | `/api/predictions` | history (`q`, `level`, paging) |
| DELETE | `/api/predictions/<id>` | remove from history |
| POST | `/api/bill/estimate` | `{units, plan_id?}` → breakdown |
| GET | `/api/analytics` | `dataset_id`, `region`, `year_from`, `year_to` |
| GET | `/api/alerts` | `status` (`unread`/`read`), `level`, paging |
| PATCH, DELETE | `/api/alerts/<id>` | `{is_read}` / dismiss |
| POST | `/api/alerts/read-all` | mark all read |
| GET, POST | `/api/households` | list / create |
| PUT, DELETE | `/api/households/<id>` | update / delete |
| POST | `/api/households/<id>/select` | switch active household |
| PUT | `/api/account` | `{name, current_password?, new_password?}` |
| POST | `/api/admin/datasets/inspect` | multipart `file` → columns, preview, suggested mapping, token |
| POST | `/api/admin/datasets` | `{token, filename, name, mapping}` → clean & import |
| GET | `/api/admin/datasets[/<id>/records]` | list datasets / records |
| GET | `/api/admin/datasets/<id>/export.csv` | cleaned data as CSV |
| DELETE | `/api/admin/datasets/<id>` | delete dataset |
| GET, POST | `/api/admin/models` | list runs / start `{dataset_ids, include_households, params}` |
| GET | `/api/admin/models/<id>?full=1` | status, metrics, logs |
| POST | `/api/admin/models/<id>/activate` | set production model |
| DELETE | `/api/admin/models/<id>` | delete run + files |
| GET, POST, PUT, DELETE | `/api/admin/tariffs[/<id>]` | tariff CRUD; `POST /<id>/default` sets the default |
| GET, PATCH, DELETE | `/api/admin/users[/<id>]` | list, change `role`/`active`, delete |

Downloads: `/reports/household.pdf`, `/exports/readings.csv`, `/exports/predictions.csv`.

## Testing

```powershell
.venv\Scripts\python -m pytest -q
```

59 tests cover:
- auth, open-redirect protection, role checks and cross-user (IDOR) protection
- CRUD and validation, CSV import/upsert, billing math, tariff validation
- preprocessing (duplicates, invalid dates, negatives, interpolation, daily → monthly)
- decomposition reconstruction and entropy
- a full upload → train → forecast → PDF pipeline
- rendering of every page

The synthetic series in `tests/conftest.py` are test fixtures only.

## Project structure

```
SmartElectricity/
├── app/
│   ├── __init__.py            app factory, error handlers, logging, context
│   ├── cli.py                 create-admin, seed-tariffs
│   ├── extensions.py          db, login manager, CSRF, SQLite FK pragma
│   ├── models/                user, household (readings, appliances, alerts), dataset, tariff, ml
│   ├── routes/                main, auth, pages, api, admin
│   ├── services/              preprocessing, datasets, decomposition, forecasting, training_jobs,
│   │                          predictions, billing, insights, analytics, dashboard, reports, series
│   ├── utils/                 validators, http helpers
│   ├── templates/             base, layouts/, components/, pages/
│   └── static/                css/ (input.css → app.css), js/ (core, components/, pages/), vendor/
├── tests/
├── instance/                  database, uploads, model files, logs (git-ignored)
├── config.py  run.py  requirements.txt  package.json  tailwind.config.js  .env.example
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `SECRET_KEY is not set` | create `.env` from `.env.example` and set a key |
| “No trained model is active yet” | an admin must upload a dataset and train a model |
| Training fails with “No series has enough history” | each series needs ≥ 17 consecutive months; lower `min_history` (≥ window) in hyperparameters |
| Forecast says it needs more months | a household needs ≥ 6 readings (≥ 12 for the hybrid model) |
| A run shows “Interrupted” | the server restarted during training; start a new run |
| Styles look unstyled after template edits | run `npm run build:css` |
| TensorFlow install fails | use 64-bit Python 3.10–3.12 |

## Future enhancements

- Weather inputs (temperature, humidity, rainfall), as used in the paper
- Real-time smart-meter ingestion (MQTT) and daily forecasting
- Email/SMS delivery of alerts
- Multi-step (3-month) forecasts with prediction intervals
- SHAP feature importance (paper §IV-G)
- PostgreSQL and cloud storage (S3) for multi-tenant deployment
