# How to get a 2026 prediction — the honest guide

For: Vaishnavi, CMR Technical Campus — IOMP project
"AI-Powered Epidemic Outbreak & Syndromic Trend Tracker".
To give to / ask: her guide, HOD sir (Dr. S. Rao Chintalapudi),
and a district surveillance officer.

## 1. The honest answer, in plain words

> "Sir, our project cannot give a 2026 prediction today, because the
> case data it learns from ends on 13 June 2022. The model only
> forecasts the next 2 weeks after the latest date it has. To predict
> 2026, we need real weekly district case counts for 2023–2026 from
> the government's IHIP system. Nobody can download that data
> themselves — it needs a login that only health officials have. So
> the next step is to ask the district surveillance officer for an
> export of that data. Once we get it, we can load it, retrain the
> model, and show a real 2026 forecast. Until then, anything labelled
> '2026 prediction' from our data would be fake, so we will not show
> one."

Facts behind that answer (do not contradict these):

- Newest case data: **13 June 2022**. Source: EpiClim (IDSP weekly
  outbreak reports, Zenodo record 14580510), cleaned file
  `data/epiclim_clean.csv` — **8,984 rows, 796,427 cases**,
  MD5 `0e89a886ad162a9a136ad761259dbbe4`.
- The model forecasts **only the next 2 weeks** from the latest date
  it has. There is **no 2026 forecast** from this data.
- Current model: gradient-boosting outbreak-probability model
  `hgb_outbreak_prob_v1`. Pooled backtest (2018–2022): PR-AUC
  **0.0476** — about **1 in 11 alerts real**. It is honest but weak;
  say so.
- IDSP events: 210 of 237 weeks imported via the Wayback Machine,
  newest event week **2026-W38**, 8,695 rows. But IDSP events are
  **outbreak events, not weekly case counts** — they NEVER feed the
  forecast.
- The EpiClim data has **zero COVID rows**, so no corona prediction
  can be shown.
- IHIP (https://ihip.mohfw.gov.in/idsp) is **login-only**: no
  self-registration, no public CSV, no public API.
- NCVBDC dengue data is **state annual totals only**, stale to
  28 Feb 2026 — it cannot be used as weekly data.

## 2. Exact steps to get a 2026 prediction, in order

### Step 1 — Who to ask, and the exact words

Ask, in this order: (1) HOD sir, to introduce you and forward the
request; (2) the **district surveillance officer** (DSO) of your
district; (3) if needed, the **state IDSP cell**.

Ask for **one** of these two things (either is enough):

- an **IHIP export** of weekly district-wise case counts, or
- a **weekly district case-count file** from the IDSP / IHIP system.

A copy-paste message for the officer is in section 4 below.

What the officer needs to do on their side: log in to IHIP,
export the weekly reports for the diseases in the project
(dengue, acute diarrhoeal disease, cholera, malaria,
chikungunya, acute encephalitis syndrome) for 2023–2026, and
share the file. There is no link Vaishnavi can open herself —
the officer's login is the only way in.

### Step 2 — The exact file format required

The new file must have **exactly the same columns** as
`data/epiclim_clean.csv` (checked in `data/README.md` and
`db/load.py` — do not invent column names):

| Column | What it means | Rule |
|---|---|---|
| `date` | Monday of the outbreak week, e.g. `2026-01-05` | **Must be a Monday**, format YYYY-MM-DD |
| `year` | Year, e.g. `2026` | Must match the date |
| `week` | Week number, e.g. `2` | Must match the date |
| `state_ut` | State / UT name, e.g. `Telangana` | Same spelling as in the old file |
| `district` | District name, e.g. `Hyderabad` | Same spelling as in the old file |
| `Latitude` | District latitude | Number; may be left blank |
| `Longitude` | District longitude | Number; may be left blank |
| `disease` | Disease name | Use the same 10 labels as the old file: Acute Diarrhoeal Disease, Dengue, Chikungunya, Cholera, Malaria, Acute Encephalitis Syndrome, Acute Gastroenteritis, Dengue + Chikungunya, Dengue + Malaria, Fever of unknown origin |
| `cases` | Cases that week | Whole number, 0 or more — **required, never blank** |
| `deaths` | Deaths that week | Whole number; may be left blank |
| `preci` | Precipitation | Number; may be left blank |
| `LAI` | Leaf Area Index (vegetation) | Number; may be left blank |
| `Temp` | Average temperature **in Kelvin** | Number; may be left blank |

Rules the loader enforces (from `db/load.py`):
- One row = one district + one disease + one week. A missing week
  means "unknown", never zero — **do not add zero rows** for weeks
  with no report.
- Do not drop duplicate rows — the loader flags them, it does not
  delete them.
- A row with no earlier report in the past 52 weeks is fine; it is
  only flagged if cases are above 10,000.
- If the file also covers 2009–2022, keep those rows in — the loader
  skips rows already loaded and only adds the new ones.

### Step 3 — How to load it (after the file arrives)

Run from the repo root, in this order:

```bash
# 1. Only if the file is the Zenodo original (Final_data.csv):
#    rebuild the cleaned file from it. Skip this step for an IHIP
#    export — that file should already be in epiclim_clean.csv format.
python scripts/clean_epiclim.py data/epiclim_final_data.csv data/epiclim_clean.csv

# 2. Check the new file first (loads nothing):
python db/load.py --db "$DATABASE_URL" --file data/epiclim_clean.csv --dry-run

# 3. Load it. --accept-new-version is REQUIRED because the file's MD5
#    is different from the approved one (0e89a886...).
python db/load.py --db "$DATABASE_URL" --file data/epiclim_clean.csv --accept-new-version

# 4. Retrain and rebuild the forecast file. Do this on your own laptop,
#    NOT on Render — Render Shell is paid-only and the free instance
#    runs out of memory while training.
python scripts/precompute_forecast.py
# This regenerates build/backend/data/forecast_hgb_v1.json.
# Commit the new JSON file with the new data.

# 5. Redeploy on Render (push the commit; Render rebuilds the services).
#    Then load the same file into the Render database from your laptop,
#    the same way it was loaded the first time (step 3, with the Render
#    DATABASE_URL).
```

### Step 4 — What to check after

On the live Render backend
(`https://epidemic-backend-istm.onrender.com`):

1. **`GET /trend`** — the total cases must now be **more than
   10,548** (the old Maharashtra-dengue total) and the row count
   must be **more than 8,984**.
2. **`GET /data-status`** — the newest date must now be in **2026**,
   not 2022-06-13.
3. **`GET /forecast2`** — the top-5 forecast must show dates in
   **2026** (the 2 weeks after the newest date). Check the
   probabilities and reasons match
   `build/backend/data/forecast_hgb_v1.json`.

Only when all three checks pass is there a real 2026 forecast.
If `/forecast2` times out (502) on the free tier, that is the known
free-tier memory limit — the precomputed file is the fix, not a
reason to fake the numbers.

## 3. What NOT to do

- **Do not fake a 2026 forecast by shifting dates.** Copying the
  2022 rows and changing the year to 2026 is inventing data. It
  breaks the project's hard rule ("never invent data") and a
  doctor-guide will spot it.
- **Do not feed IDSP event PDFs into the case series.** IDSP weekly
  PDFs are outbreak *events* (one row per outbreak), not weekly
  case counts per district. Mixing them into `disease_reports`
  would corrupt the case series. They stay in their own table and
  are shown on the Outbreaks screen only.
- **Do not use NCVBDC annual totals as weekly data.** NCVBDC dengue
  figures are one total per state per year, stale to 28 Feb 2026.
  Splitting an annual total into 52 weekly rows would be invented
  weekly data.
- **Do not use the old Prophet/XGBoost models** for the new forecast
  — they lose to predicting zero on Maharashtra dengue and were
  replaced by the gradient-boosting model.
- **Do not show a corona prediction.** There are zero COVID rows in
  the data; a COVID forecast from this data is impossible.

## 4. Copy-paste message to the surveillance officer

> Respected Sir/Madam,
>
> I am G. Vaishnavi, a B.Tech student (CSE, AI & ML) at CMR
> Technical Campus, Hyderabad. For my IOMP project, "AI-Powered
> Epidemic Outbreak & Syndromic Trend Tracker", guided by
> Dr. S. Rao Chintalapudi, Head of the Department, I have built a
> disease-outbreak forecasting system using IDSP weekly data up to
> June 2022.
>
> To make the system useful for the present day, I need weekly
> district-wise case counts for 2023–2026 for dengue, acute
> diarrhoeal disease, cholera, malaria, chikungunya and acute
> encephalitis syndrome. May I request an export of these weekly
> reports from IHIP/IDSP for our district (and, if possible, the
> state), in CSV or Excel format? I need only aggregate case counts
> per district per week — no patient names or personal details.
>
> I will use the data only for this academic project and will cite
> IDSP/IHIP as the source. I would be grateful for your guidance on
> the correct procedure to request this export.
>
> Thanking you,
> G. Vaishnavi, CMR Technical Campus, Hyderabad
