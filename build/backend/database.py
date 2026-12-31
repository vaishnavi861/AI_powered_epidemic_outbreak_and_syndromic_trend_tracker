"""Day 4 — database helper for the epidemic tracker backend.

Postgres is the ONLY source of truth. There is no CSV fallback:
the backend requires DATABASE_URL and refuses to start without a
reachable Postgres database (see ``Database.ensure_connected``,
called from the FastAPI startup event in main.py).

* DATABASE_URL comes from the environment only — never hardcode a
  password here. Example:
  postgresql://postgres:YOUR_PASSWORD@localhost:5432/epidemic_tracker
* The Phase 1 tables (db/migrations/001_init.sql) are read and
  written directly: disease_reports (joined to districts for the
  state/district names and LGD codes) and the live view
  v_disease_reports_live. Every read filters is_test = FALSE, so
  test/synthetic rows can never appear in a live response.
  CSV files are loader INPUT only — the loader lives in db/load.py
  and is the only thing that reads a CSV; this module never opens
  one, except POST /ingest, which writes the upload to a temp file
  and runs it through the same db/load.py validation + flagging.
* ``import main`` must still succeed when Postgres is down: the
  connection is made lazily. The failure is then visible at
  startup (the startup event raises) and at request time (every
  method raises ``RuntimeError`` with a plain message) — never
  silently replaced by other data.
"""

import os

import pandas as pd

# ------------------------------------------------------------------
# Verified numbers — do not change without a source.
# ------------------------------------------------------------------
# Bed totals: "Health Dynamics of India 2022-23", Ministry of Health
# and Family Welfare (MoHFW), as on 31.03.2023. Total beds in
# government + private hospitals, by state.
# The 2010-11 HMIS file has NO bed counts and NO districts, so it
# cannot give bed numbers — that is why this small table exists.
BED_TOTALS = {
    "India": 818661,
    "Maharashtra": 62289,
    "Telangana": 21612,
}

# Assumption, stated openly: about 10% of dengue cases need a
# hospital bed. This is NOT a measured rate — no file we have
# measures it. It is only used to turn "forecast cases" into
# "beds needed". Say so if asked.
HOSPITALISATION_RATE_DENGUE = 0.10


class Database:
    """One object the routes use. Postgres only, connected lazily."""

    def __init__(self):
        # The only mode there is. Kept as an attribute so the health
        # check can report it (GET / reports database_mode "postgres").
        self.mode = "postgres"
        self._conn = None
        self._aes_cache = None
        self._url = os.environ.get("DATABASE_URL", "").strip()
        self._error = None
        if not self._url:
            self._error = (
                "DATABASE_URL is not set. The backend reads only from "
                "Postgres — there is no CSV fallback. Set DATABASE_URL "
                "in the environment or in build/backend/.env, e.g. "
                "postgresql://postgres:YOUR_PASSWORD@localhost:5432/"
                "epidemic_tracker (see build/.env.example and the "
                "docker-compose setup)."
            )

    def ensure_connected(self):
        """Connect to Postgres (first call only), or raise a clear error.

        Raises RuntimeError when DATABASE_URL is missing, when
        psycopg2 is not installed, or when Postgres cannot be
        reached. Called by the FastAPI startup event (so the server
        refuses to start without a database) and by every method
        below (so a lost connection fails loudly at request time
        instead of returning invented data).
        """
        if self._conn is not None:
            return self._conn
        if self._error is not None:
            raise RuntimeError(self._error)
        try:
            import psycopg2
        except ImportError:
            raise RuntimeError(
                "psycopg2 is not installed, so the backend cannot talk "
                "to Postgres. Install it with: "
                "pip install -r requirements.txt"
            )
        try:
            self._conn = psycopg2.connect(self._url, connect_timeout=5)
        except Exception as exc:  # noqa: BLE001 - report, don't fall back
            raise RuntimeError(
                "Could not connect to Postgres (DATABASE_URL is set but "
                f"the database did not answer: {exc}). Check that "
                "Postgres is running and DATABASE_URL is right — "
                "there is no CSV fallback to fall back to."
            )
        return self._conn

    def _cursor(self):
        """A cursor on the live connection (connects first if needed)."""
        return self.ensure_connected().cursor()

    def latest_date(self):
        """Newest week in the store, as a date string, or None."""
        cur = self._cursor()
        cur.execute("SELECT MAX(report_date) FROM disease_reports "
                    "WHERE is_test = FALSE")
        row = cur.fetchone()
        cur.close()
        return str(row[0]) if row and row[0] else None

    def infrastructure(self, state):
        """REAL hospital infrastructure (total beds) for one state.

        Reads hospital_infrastructure (migration 010), transcribed from
        Health Dynamics of India (MoHFW) — the NEWEST edition first
        (2024-25, as on 31.03.2025), with the 2022-23 edition alongside.
        State-level ONLY: no district-level bed dataset exists publicly,
        so this never returns a district figure and never apportions
        the state total. Returns None when the table is empty/missing
        (e.g. migrations not run yet) instead of raising, so the beds
        endpoint degrades to "not available" rather than crashing.
        EpiClim splits Dadra & Nagar Haveli / Daman & Diu; HDI reports
        them combined — the combined row is returned with that note.
        """
        if not state:
            return None
        # All-India total (30 Dec 2026 fix): there is no "All India"
        # row in hospital_infrastructure — the CSV holds state rows
        # only, so India totals returned null on Render. Compute the
        # national total by summing the state rows already loaded;
        # no re-load needed. ICU national row excluded from the sum
        # (it would double-count; it is reported in editions only
        # for its own row).
        if state.strip().lower() in ("all india", "india"):
            try:
                cur = self._cursor()
                cur.execute(
                    "SELECT source_name, source_url, as_on_date,"
                    " facility_type, SUM(total_beds)"
                    " FROM hospital_infrastructure"
                    " WHERE total_beds IS NOT NULL"
                    " AND facility_type <> 'ICU beds (total)'"
                    " GROUP BY source_name, source_url, as_on_date,"
                    " facility_type"
                    " ORDER BY as_on_date DESC, facility_type")
                rows = cur.fetchall()
                cur.close()
            except Exception:  # noqa: BLE001
                try:
                    self._conn.rollback()
                except Exception:  # noqa: BLE001
                    pass
                return None
            if not rows:
                return None
            editions = {}
            for source_name, source_url, as_on, facility, beds in rows:
                ed = editions.setdefault(source_name, {
                    "source": source_name, "source_url": source_url,
                    "as_on_date": str(as_on), "breakdown": [],
                    "total_beds": 0})
                ed["breakdown"].append({"facility_type": facility,
                                        "total_beds": int(beds)})
                ed["total_beds"] += int(beds)
            newest = max(editions.values(), key=lambda e: e["as_on_date"])
            return {"state": "All India", "hdi_state": "All India",
                    "total_beds": newest["total_beds"],
                    "breakdown": newest["breakdown"],
                    "source": newest["source"],
                    "source_url": newest["source_url"],
                    "as_on_date": newest["as_on_date"],
                    "editions": sorted(editions.values(),
                                       key=lambda e: e["as_on_date"],
                                       reverse=True),
                    "note": ("Total beds in public facilities across all "
                             "States/UTs, summed from the state rows. "
                             "These are TOTAL beds, not free beds; free "
                             "beds come only from hospital reports. "
                             "District beds are not publicly available.")}
        hdi_state = state
        merged_note = None
        if state.strip().lower() in ("dadra and nagar haveli", "daman and diu"):
            hdi_state = "The Dadra and Nagar Haveli and Daman and Diu"
            merged_note = ("HDI reports Dadra and Nagar Haveli and Daman "
                           "and Diu combined, so this is the combined total "
                           "for both UTs, not this UT alone.")
        try:
            cur = self._cursor()
            cur.execute(
                "SELECT source_name, source_url, as_on_date, facility_type,"
                " total_beds FROM hospital_infrastructure"
                " WHERE lower(state_ut) = lower(%s) AND total_beds IS NOT NULL"
                " ORDER BY as_on_date DESC, facility_type",
                (hdi_state,))
            rows = cur.fetchall()
            cur.close()
        except Exception:  # noqa: BLE001 - table may not exist yet
            try:
                self._conn.rollback()
            except Exception:  # noqa: BLE001
                pass
            return None
        if not rows:
            return None
        editions = {}
        for source_name, source_url, as_on, facility, beds in rows:
            ed = editions.setdefault(source_name, {
                "source": source_name, "source_url": source_url,
                "as_on_date": str(as_on), "breakdown": [], "total_beds": 0})
            ed["breakdown"].append({"facility_type": facility,
                                    "total_beds": int(beds)})
            ed["total_beds"] += int(beds)
        newest = max(editions.values(), key=lambda e: e["as_on_date"])
        out = {"state": state, "hdi_state": hdi_state,
               "total_beds": newest["total_beds"],
               "breakdown": newest["breakdown"],
               "source": newest["source"], "source_url": newest["source_url"],
               "as_on_date": newest["as_on_date"],
               "editions": sorted(editions.values(),
                                  key=lambda e: e["as_on_date"], reverse=True),
               "note": ("Total beds in public facilities, by facility type. "
                        "State total only — no district-level bed data exists "
                        "publicly, so this is NOT the district's beds. "
                        "These are TOTAL beds, not free beds; free beds come "
                        "only from hospital reports.") +
                       (f" {merged_note}" if merged_note else "")}
        return out

    def ingest_rows(self, valid, is_test=False):
        """Load validated rows from an upload (see ingest.py).

        Postgres only. The upload is written to a temp CSV and run
        through the SAME validation + flagging as db/load.py
        (Mondays, cases >= 0, duplicate/outlier/deaths/Temp flags),
        then inserted into disease_reports. Pass is_test=True for a
        TEST upload: those rows are stored with is_test = TRUE and
        never appear in the live view or in alerts (Stage 0 fix,
        25 Dec 2026 — the endpoint previously had no way to mark a
        test upload, so test rows would have polluted live data).
        Rows already present (same content hash + occurrence) are
        skipped, never double-counted. Returns {"rows_added",
        "new_latest_date", "states", "districts"}.
        """
        import importlib.util
        import tempfile

        loader_path = os.path.join(
            os.path.dirname(__file__), "..", "..", "db", "load.py")
        spec = importlib.util.spec_from_file_location(
            "phase1_loader", os.path.abspath(loader_path))
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)
        # Write the validated DataFrame back to the loader's CSV
        # format (same columns as epiclim_clean.csv) in a temp file.
        tmp = tempfile.NamedTemporaryFile(
            "w", suffix=".csv", delete=False, newline="", encoding="utf-8")
        try:
            import csv as _csv
            writer = _csv.writer(tmp)
            writer.writerow(loader.EXPECTED_COLUMNS)
            for _, r in valid.iterrows():
                writer.writerow([
                    pd.to_datetime(r["date"]).date().isoformat(),
                    int(pd.to_datetime(r["date"]).isocalendar().year),
                    int(pd.to_datetime(r["date"]).isocalendar().week),
                    str(r["state_ut"]), str(r["district"]),
                    "" if pd.isna(r.get("Latitude")) else r["Latitude"],
                    "" if pd.isna(r.get("Longitude")) else r["Longitude"],
                    str(r["disease"]), int(r["cases"]),
                    "" if pd.isna(r.get("deaths")) else int(r["deaths"]),
                    "" if pd.isna(r.get("preci")) else r["preci"],
                    "" if pd.isna(r.get("LAI")) else r["LAI"],
                    "" if pd.isna(r.get("Temp")) else r["Temp"],
                ])
            tmp.close()
            records, errors = loader.read_and_validate(tmp.name)
            if errors:
                raise ValueError(
                    "Upload failed validation: " + "; ".join(errors[:5]))
            stats = loader.compute_flags(records)
            cur = self._cursor()
            # Districts: insert unknown ones as 'unconfirmed' (never guess a code).
            district_ids = {}
            for r in records:
                key = (r["state_ut"], r["district"])
                if key in district_ids:
                    continue
                cur.execute(
                    "INSERT INTO districts (state_ut, district_original, "
                    "latitude, longitude, mapping_status) "
                    "VALUES (%s, %s, %s, %s, 'unconfirmed') "
                    "ON CONFLICT (state_ut, district_original) DO UPDATE SET "
                    "state_ut = EXCLUDED.state_ut RETURNING id",
                    (r["state_ut"], r["district"],
                     r["latitude"], r["longitude"]))
                district_ids[key] = cur.fetchone()[0]
            cur.execute("SELECT row_hash, occurrence FROM disease_reports")
            present = {(h, o) for h, o in cur.fetchall()}
            loaded = 0
            for r in records:
                if (r["row_hash"], r["occurrence"]) in present:
                    continue
                cur.execute(
                    "INSERT INTO disease_reports (report_date, report_year, "
                    "report_week, district_id, disease, cases, deaths, preci, "
                    "lai, temp_k, is_test, duplicate_flag, duplicate_group_id, "
                    "outlier_flag, outlier_reason, deaths_exceeds_cases, "
                    "temp_flag, review_status, row_hash, occurrence) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
                    "%s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (row_hash, occurrence) DO NOTHING",
                    (r["date"], r["year"], r["week"],
                     district_ids[(r["state_ut"], r["district"])],
                     r["disease"], r["cases"], r["deaths"], r["preci"],
                     r["lai"], r["temp_k"], bool(is_test),
                     r["duplicate_flag"],
                     r.get("duplicate_group_id"), r["outlier_flag"],
                     r["outlier_reason"], r["deaths_exceeds_cases"],
                     r["temp_flag"], r["review_status"], r["row_hash"],
                     r["occurrence"]))
                if cur.rowcount:
                    loaded += 1
            self._conn.commit()
            cur.close()
        finally:
            os.unlink(tmp.name)
        self._aes_cache = None  # clusters must be recomputed on new data
        return {
            "rows_added": loaded,
            "new_latest_date": self.latest_date(),
            "states": sorted({r["state_ut"] for r in records}),
            "districts": sorted({r["district"] for r in records}),
        }

    # -- weekly series ------------------------------------------------
    def weekly_series(self, state, disease, district=None):
        """Weekly cases for one state+disease (optionally one district).

        Returns a DataFrame with columns ds (Monday) and y (cases),
        one row per week, missing weeks filled with 0 — exactly like
        Day 1 and Day 2 did. Sorted oldest first. NOTE: the fill is
        a modelling-time transform for the legacy forecaster only;
        the stored data has NO zero-filled rows (a missing week means
        unknown). Phase 2 replaces this with an honest outbreak-
        probability model and will not fill zeros.
        """
        sql = (
            "SELECT dr.report_date AS ds, SUM(dr.cases) AS y "
            "FROM disease_reports dr JOIN districts d "
            "ON dr.district_id = d.id "
            "WHERE lower(d.state_ut) = lower(%s) AND lower(dr.disease) = lower(%s) "
            "AND dr.is_test = FALSE "
        )
        params = [state, disease]
        if district:
            sql += "AND lower(d.district_original) = lower(%s) "
            params.append(district)
        sql += "GROUP BY dr.report_date ORDER BY dr.report_date"
        cur = self._cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        weekly = pd.DataFrame(rows, columns=["ds", "y"])
        weekly["ds"] = pd.to_datetime(weekly["ds"])
        if weekly.empty:
            return weekly
        weekly = weekly.sort_values("ds")
        full = pd.DataFrame(
            {"ds": pd.date_range(weekly["ds"].min(), weekly["ds"].max(),
                                 freq="W-MON")}
        )
        return full.merge(weekly, on="ds", how="left").fillna({"y": 0})

    def weekly_features(self, state, disease, district=None):
        """Weekly cases + mean rain + mean temperature, for XGBoost.

        Returns a DataFrame with ds (Monday), y (cases), preci
        (mean rain that week), Temp (mean temperature, Kelvin).
        Missing weeks are filled with 0 cases; their weather is
        missing (NaN) — the XGBoost code drops rows without
        complete lag features, exactly like Day 2 did.
        """
        sql = (
            "SELECT dr.report_date AS ds, SUM(dr.cases) AS y, "
            "AVG(dr.preci) AS preci, AVG(dr.temp_k) AS Temp "
            "FROM disease_reports dr JOIN districts d "
            "ON dr.district_id = d.id "
            "WHERE lower(d.state_ut) = lower(%s) AND lower(dr.disease) = lower(%s) "
            "AND dr.is_test = FALSE "
        )
        params = [state, disease]
        if district:
            sql += "AND lower(d.district_original) = lower(%s) "
            params.append(district)
        sql += "GROUP BY dr.report_date ORDER BY dr.report_date"
        cur = self._cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        weekly = pd.DataFrame(rows, columns=["ds", "y", "preci", "Temp"])
        weekly["ds"] = pd.to_datetime(weekly["ds"])
        if weekly.empty:
            return weekly
        weekly = weekly.sort_values("ds")
        full = pd.DataFrame(
            {"ds": pd.date_range(weekly["ds"].min(), weekly["ds"].max(),
                                 freq="W-MON")}
        )
        merged = full.merge(weekly, on="ds", how="left")
        merged["y"] = merged["y"].fillna(0)
        return merged

    def last_weeks(self, state, disease, weeks=52, district=None):
        """Most recent `weeks` rows of the weekly series, oldest first."""
        series = self.weekly_series(state, disease, district)
        return series.tail(weeks)

    def total_cases(self, state, disease, district=None):
        """Total reported cases for this state+disease in the database."""
        series = self.weekly_series(state, disease, district)
        return int(series["y"].sum()) if not series.empty else 0

    def data_row_count(self, state, disease, district=None):
        """How many RAW rows (district-week reports) the database has
        for this state+disease — before the weekly series is filled
        with zero weeks. This is the honest size of the data: a filled
        series can be 600 weeks long while only 47 of those weeks
        were ever reported (Telangana dengue). Forecasting needs
        real reports, not filled zeros, so the forecast rule uses
        this count, not the filled-series length."""
        sql = ("SELECT COUNT(*) FROM disease_reports dr "
               "JOIN districts d ON dr.district_id = d.id "
               "WHERE lower(d.state_ut) = lower(%s) AND lower(dr.disease) = lower(%s) "
               "AND dr.is_test = FALSE ")
        params = [state, disease]
        if district:
            sql += "AND lower(d.district_original) = lower(%s) "
            params.append(district)
        cur = self._cursor()
        cur.execute(sql, params)
        n = cur.fetchone()[0]
        cur.close()
        return int(n)

    def state_totals(self, disease):
        """One row per state with real data for a disease:
        raw report rows, total cases, district count, first and last
        week. Sorted by total cases, biggest first. Powers the
        dashboard's state picker and 'Other states' table."""
        cur = self._cursor()
        cur.execute(
            "SELECT d.state_ut, COUNT(*), SUM(dr.cases), "
            "COUNT(DISTINCT d.district_original), MIN(dr.report_date), MAX(dr.report_date) "
            "FROM disease_reports dr JOIN districts d ON dr.district_id = d.id "
            "WHERE lower(dr.disease) = lower(%s) AND dr.is_test = FALSE "
            "GROUP BY d.state_ut ORDER BY SUM(dr.cases) DESC",
            (disease,),
        )
        rows = [
            {"state": s, "rows": int(r), "total_cases": int(c),
             "districts": int(d), "first_week": str(f),
             "last_week": str(l)}
            for s, r, c, d, f, l in cur.fetchall()
        ]
        cur.close()
        return rows

    def district_totals(self, state, disease):
        """Districts of one state, ranked by total cases for the
        disease. Powers the dashboard's district table for ANY state
        (the old frontend only knew Maharashtra district names)."""
        cur = self._cursor()
        cur.execute(
            "SELECT d.district_original, COUNT(*), SUM(dr.cases) "
            "FROM disease_reports dr JOIN districts d ON dr.district_id = d.id "
            "WHERE lower(d.state_ut) = lower(%s) AND lower(dr.disease) = lower(%s) AND dr.is_test = FALSE "
            "GROUP BY d.district_original ORDER BY SUM(dr.cases) DESC",
            (state, disease),
        )
        rows = [
            {"district": d, "rows": int(r), "total_cases": int(c)}
            for d, r, c in cur.fetchall()
        ]
        cur.close()
        return rows

    # -- Nipah AES clusters -------------------------------------------
    def aes_clusters(self):
        """Flagged AES clusters — the Day 6 Nipah early-warning rule,
        run live on the data (same rule as
        build/nipah/nipah_aes_detection.py, which prints 44 clusters
        across 17 districts when run on the loaded file).

        Rule, per district: baseline = mean AES cases in the previous
        8 weeks; FLAG a week if cases > baseline + 2, or baseline < 1
        and cases >= 3. A district's first AES week is never flagged
        (no history to compare against). A flag means INVESTIGATE,
        not Nipah confirmed — most AES is other viruses. Results are
        cached on the Database object (they only change after an
        ingest, which clears the cache)."""
        if self._aes_cache is not None:
            return self._aes_cache
        cur = self._cursor()
        cur.execute(
            "SELECT dr.report_date, d.state_ut, d.district_original, dr.cases "
            "FROM disease_reports dr JOIN districts d ON dr.district_id = d.id "
            "WHERE dr.disease = 'Acute Encephalitis Syndrome' AND dr.is_test = FALSE"
        )
        aes = pd.DataFrame(
            cur.fetchall(),
            columns=["date", "state_ut", "district", "cases"],
        )
        cur.close()
        aes["date"] = pd.to_datetime(aes["date"])
        flagged = []
        for (state, district), group in aes.groupby(["state_ut", "district"]):
            weekly = group.set_index("date").resample("W-MON")["cases"].sum()
            full = pd.date_range(weekly.index.min(), weekly.index.max(),
                                 freq="W-MON")
            weekly = weekly.reindex(full, fill_value=0)
            baseline = weekly.shift(1).rolling(window=8, min_periods=1).mean()
            for week, cases, base in zip(weekly.index, weekly.values,
                                         baseline.values):
                if pd.isna(base):
                    continue  # first AES week: no baseline, never flagged
                cases = int(cases)
                if cases > base + 2 or (base < 1 and cases >= 3):
                    flagged.append({
                        "district": str(district),
                        "state": str(state),
                        "week": str(week.date()),
                        "cases": cases,
                        "baseline_8w": round(float(base), 1),
                        "reason": (
                            "New appearance — almost no AES in the last "
                            "8 weeks" if base < 1
                            else "Spike above recent average"
                        ),
                    })
        flagged.sort(key=lambda r: r["week"], reverse=True)
        self._aes_cache = flagged
        return flagged

    # -- model scores --------------------------------------------------
    def model_runs(self):
        """The real model-run rows, from the Postgres model_runs table
        only (seeded by db/migrations/003_model_runs_alerts.sql with
        the verified Day 1 / Day 2 scores). No hard-coded fallback:
        if the table is empty or missing, the caller gets that
        failure, not invented scores."""
        cur = self._cursor()
        cur.execute(
            "SELECT model, test_year, mae, rmse, notes "
            "FROM model_runs ORDER BY model, test_year"
        )
        rows = [
            {"model": m, "test_year": int(y), "mae": float(a),
             "rmse": float(r), "notes": n}
            for m, y, a, r, n in cur.fetchall()
        ]
        cur.close()
        return rows

    # -- alerts ---------------------------------------------------------
    def list_alerts(self, state=None, disease=None, limit=50):
        """Alerts, newest first. Never invents rows — starts empty."""
        sql = ("SELECT id, state_ut, district, disease, alert_date, "
               "forecast_cases, threshold, message, created_at "
               "FROM alerts ")
        clauses, params = [], []
        if state:
            clauses.append("state_ut = %s")
            params.append(state)
        if disease:
            clauses.append("disease = %s")
            params.append(disease)
        if clauses:
            sql += "WHERE " + " AND ".join(clauses) + " "
        sql += "ORDER BY created_at DESC LIMIT %s"
        params.append(limit)
        cur = self._cursor()
        cur.execute(sql, params)
        rows = [
            {"id": i, "state": s, "district": d, "disease": dis,
             "alert_date": str(ad), "forecast_cases": float(f),
             "threshold": float(t), "message": m,
             "created_at": str(c)}
            for i, s, d, dis, ad, f, t, m, c in cur.fetchall()
        ]
        cur.close()
        return rows

    def save_alert(self, alert):
        """Write one alert row. Returns the saved alert (with id)."""
        cur = self._cursor()
        cur.execute(
            "INSERT INTO alerts (state_ut, district, disease, "
            "alert_date, forecast_cases, threshold, message) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id, created_at",
            (alert["state"], alert.get("district"), alert["disease"],
             alert["alert_date"], alert["forecast_cases"],
             alert["threshold"], alert["message"]),
        )
        new_id, created = cur.fetchone()
        self._conn.commit()
        cur.close()
        return {**alert, "id": new_id, "created_at": str(created)}


# One shared instance, created when the app starts. The connection
# itself is made lazily by ensure_connected() — importing this
# module never touches the network, so `import main` succeeds even
# when Postgres is down; the FastAPI startup event then refuses to
# start the server without a database.
db = Database()
