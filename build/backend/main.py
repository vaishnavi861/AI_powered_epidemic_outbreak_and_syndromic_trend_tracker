"""Day 4 — FastAPI backend for the epidemic tracker.

Run it (Windows, VS Code terminal):
    pip install -r requirements.txt
    uvicorn main:app --reload
Then open http://127.0.0.1:8000/docs

APIs (4, plus /models):
    GET  /          health check — project name, status, database mode
    GET  /forecast  Prophet forecast, next 4 weeks (default)
    GET  /trend     weekly cases so far
    GET  /beds      total beds vs beds needed from the forecast
    GET  /alerts    surge alerts, newest first
    POST /alerts/check  check the forecast against the alert rule
    GET  /alerts/xgboost-check  observed-surge check + XGBoost/SHAP reasons
    POST /ingest    upload a new weekly CSV (same format as epiclim_clean.csv)
    GET  /models    the 4 real model test scores (Prophet vs XGBoost)
    GET  /states    real per-state totals for a disease (picker + table)
    GET  /districts real per-district totals for a state+disease
    GET  /nipah/clusters  the 44 flagged AES clusters (Day 6 rule)

Forecast honesty rule (24 Dec 2026): a forecast needs at least
MIN_ROWS_TO_FORECAST raw district-week reports. The old check only
looked at the filled weekly-series length, which is mostly zeros —
Telangana dengue has 568 filled weeks but only 47 real reports, and
Prophet happily fitted that and returned a forecast (and /beds then
turned it into "beds needed: 0"). Delhi was worse: 18 reports, and
the forecast was -597 cases for Jan 2019. Both are now refused
with a plain 400, "too little data to forecast".

Postgres is the only database (see database.py): the server
refuses to start without a reachable DATABASE_URL, and every
endpoint reads the Day 3 Postgres + TimescaleDB tables. There
is no CSV fallback — CSV files are loader input only. The health
check says which database mode is running ("postgres").
"""

from datetime import date, datetime, timezone
import os
import threading

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from auth import UserStore, register_auth_routes, require_permission
from beds import apportion_district_beds
from database import BED_TOTALS, HOSPITALISATION_RATE_DENGUE, db
from forecasting import PROPHET_AVAILABLE, clear_forecast_cache, get_forecast
from ingest import IngestFileError, validate_upload
from lab import LabResultError, load_lab_results, register_lab_routes, save_lab_result
from pooled_forecast import MIN_RAW_REPORTS, forecast_thin_state
from sms import SMS_PROVIDER  # legacy sms.py: only the provider name is still read here; alert delivery now goes through alert_notify.py (shared gate: mail + SMS)
from models import (
    AlertCheckResponse,
    AlertItem,
    BedsResponse,
    DistrictTotal,
    ForecastResponse,
    ForecastWeek,
    HealthResponse,
    IngestResponse,
    ModelRun,
    NipahCluster,
    StateTotal,
    TrendResponse,
    TrendWeek,
    XGBoostCheckResponse,
)
from xgboost_alert import xgboost_check

app = FastAPI(
    title="AI-Powered Epidemic Outbreak & Syndromic Trend Tracker",
    description=(
        "Day 4 backend. Prophet forecasts, weekly trends, bed need "
        "vs total beds, and surge alerts. Data: EpiClim weekly "
        "district data 2009-2022."
    ),
    version="0.1.0",
)

# --- CORS (27 Dec 2026, for Render hosting) --------------------------------
# The dashboard on a laptop reaches the backend through the Vite /api
# proxy, so it never needed CORS. On Render the frontend is a separate
# origin (a Static Site), so the browser blocks its calls unless the
# backend explicitly allows that origin. Allowed origins come from the
# environment only — never hardcode a deployed URL here:
#   CORS_ORIGINS=https://<frontend>.onrender.com,https://tracker.example.in
# or a single FRONTEND_URL. Local dev (5173) is always allowed.
# With no env var set, only the local dev origins are allowed.
from fastapi.middleware.cors import CORSMiddleware

_CORS_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "CORS_ORIGINS", os.environ.get("FRONTEND_URL", "")
    ).split(",")
    if o.strip()
]
_CORS_ORIGINS += [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(_CORS_ORIGINS)),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _require_database():
    """Refuse to start without Postgres.

    database.py connects lazily so `import main` still succeeds
    when the database is down — this is where the failure becomes
    visible: uvicorn exits with the plain message instead of
    serving a backend that answers from anywhere else. There is
    no CSV fallback.
    """
    db.ensure_connected()

# --- Limits integration (25 Dec 2026) -------------------------------------
# Auth: /auth/login, /auth/register (admin-only), /auth/me. The users
# file can be pointed elsewhere for testing with USERS_PATH; default
# is build/backend/users.json (git-ignored, hashes only — never commit
# it, and never ship it in the zip). JWT_SECRET must be set in the
# environment or build/backend/.env — there is no default secret.
_USER_STORE = UserStore(os.environ["USERS_PATH"]) if os.environ.get("USERS_PATH") else UserStore()
register_auth_routes(app, store=_USER_STORE)

# Lab: register_lab_routes adds GET /lab-results (public read) and an
# UNPROTECTED POST /lab-results. The write endpoint must require
# permission, so the unprotected POST is removed right after
# registering and replaced below with a protected one that uses the
# same lab.save_lab_result validation/storage.
register_lab_routes(app)
app.router.routes = [
    r for r in app.router.routes
    if not (getattr(r, "path", None) == "/lab-results"
            and "POST" in getattr(r, "methods", set()))
]


class LabResultIn(BaseModel):
    """Same fields as lab.py's LabResultIn (kept here so the
    protected POST can be declared with the permission dependency)."""
    district: str
    disease: str
    week: str
    samples_tested: int = Field(ge=0)
    positives: int = Field(ge=0)
    confirmation_status: str
    lab_name: str
    reference: str
    state_ut: str = ""
    test_method: str = ""
    result_date: str = ""
    notes: str = ""


@app.post("/lab-results", status_code=201)
def submit_lab_result(
    body: LabResultIn,
    user=Depends(require_permission("lab-results:write")),
):
    """Submit one lab-confirmation result (admin / state officer
    only — see auth.ROLE_PERMISSIONS). Validated by lab.py: Monday
    week, counts >= 0, positives <= samples, status ladder rules.
    Returns 400 on invalid input. Stored in lab_results.json."""
    try:
        return save_lab_result(body.model_dump(exclude_none=True))
    except LabResultError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/forecast/thin")
def thin_forecast(
    state: str = Query(..., description="State, e.g. Telangana"),
    disease: str = Query("Dengue"),
    weeks: int = Query(4, ge=1, le=4),
):
    """Pooled-XGBoost forecast for thin states (20-99 raw reports).

    Returns the pooled forecast WITH its label, raw-report count,
    last observed week and 95% interval — never just the point
    forecast. States with < 20 raw reports (Delhi 18, Gujarat 13,
    Andhra Pradesh 15) are refused with HTTP 400 naming the row
    count. States with >= 100 reports should use GET /forecast
    (their own Prophet model), not this. Backtest: Telangana
    MAE 3.4 (flattery — 50/52 weeks zero), Uttar Pradesh MAE 160.8 /
    RMSE 851.0 (missed the 5,768-case week). See
    docs/THIN-STATE-FORECAST.md."""
    try:
        return forecast_thin_state(state, disease, weeks=weeks)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/data-status")
def data_status():
    """What data this server actually has, and what it does not.

    Public (read-only). Data ends 16 May 2022 in the EpiClim file —
    there is no public live weekly district feed (IHIP is login-only;
    see docs/LIVE-DATA.md for the human-export workflow)."""
    maha = db.weekly_series("Maharashtra", "Dengue")
    last_maha = str(maha["ds"].max().date()) if not maha.empty else None
    data_end = last_maha
    try:
        lab_count = len(load_lab_results()["records"])
    except Exception:
        lab_count = 0
    sms_recipients = bool(os.environ.get("ALERT_SMS_RECIPIENTS", "").strip())
    return {
        "data_ends": data_end,
        "last_maharashtra_dengue_week": last_maha,
        "database_mode": db.mode,
        "live_feed": {
            "status": "not_available",
            "note": "No public machine-readable live weekly district "
                    "feed exists. IHIP (the live IDSP system) is "
                    "login-only with no public export/API. Live data "
                    "arrives when a health authority with IHIP access "
                    "exports a weekly CSV and uploads it via "
                    "POST /ingest — see docs/LIVE-DATA.md.",
        },
        "lab_link": {
            "status": "ready_no_credentials",
            "lab_results_stored": lab_count,
            "note": "POST /lab-results accepts validated lab results "
                    "(admin/state officer). No lab credentials are "
                    "checked yet — IHIP lab user IDs are issued via "
                    "the District Surveillance Officer. Case study: "
                    "Dec 2026 Telangana Nipah, 7 cases / 5 deaths, "
                    "RT-PCR confirmed at ICMR-NIV Pune (WHO DON634) "
                    "— see docs/LAB-LINK.md.",
        },
        "sms": {
            "provider": SMS_PROVIDER,
            "recipients_configured": sms_recipients,
            "status": "mock" if SMS_PROVIDER == "mock" else "not_configured",
            "note": "Mock mode records to sms_outbox.json and sends "
                    "no real SMS. Real sending needs a Twilio "
                    "account (see SMS-SETUP.md).",
        },
        "email": {
            "status": "not_configured",
            "note": "Email alerts are not wired in yet — no email is "
                    "sent by this server. Gmail is the connected "
                    "mailbox; see sms.py / SMS-SETUP.md.",
        },
    }


# The alert rule, stated openly (also in the README):
# alert when the biggest forecast week is more than 2x the average
# of the last 4 real weeks.
ALERT_MULTIPLIER = 2.0

# Minimum raw district-week reports needed before a forecast is
# honest. Maharashtra dengue has 378, Tamil Nadu 220, Karnataka
# 190, Kerala 168, West Bengal 150 — all pass. The next state down
# is Uttar Pradesh with 57, then Telangana 47, Bihar 34, Delhi 18,
# Gujarat 13, Andhra Pradesh 15 — all refused. 100 sits between
# them and is a round, defensible line: at least 100 real weekly
# reports, not filled-in zero weeks.
MIN_ROWS_TO_FORECAST = 100


def _too_thin_to_forecast(state, disease, district=None):
    """Plain-language refusal when the raw data is too thin.
    Returns the message, or None when forecasting is allowed."""
    rows = db.data_row_count(state, disease, district)
    if rows < MIN_ROWS_TO_FORECAST:
        where = f"{disease} in {state}" + (f", {district}" if district else "")
        return (
            f"Too little data to forecast {where}: only {rows} weekly "
            f"reports in the file, and a forecast needs at least "
            f"{MIN_ROWS_TO_FORECAST}. Showing a forecast from this "
            f"little data would be guessing, so none is shown."
        )
    return None


def _backtest_for(state, disease):
    """Real test scores for this state+disease, if we have them.

    Only Maharashtra dengue was ever backtested (Day 1 and Day 2),
    so only that combo has scores. Anything else says so plainly.
    """
    if state == "Maharashtra" and disease == "Dengue":
        return {
            "prophet_2021": {"mae": 14.1, "rmse": 20.4},
            "prophet_2022": {"mae": 5.9, "rmse": 8.6},
            "xgboost_2021": {"mae": 14.6, "rmse": 21.4},
            "xgboost_2022": {"mae": 17.4, "rmse": 22.5},
            "note": "Tested in Google Colab, Day 1 (Prophet) and Day 2 "
                    "(XGBoost). 2021 is the full 52-week test; 2022 is "
                    "thin (only 3 weeks had cases).",
        }
    return {
        "note": f"No backtest scores exist yet for {disease} in {state}. "
                "Only Maharashtra dengue was backtested (Day 1, Day 2)."
    }


def _forecast_or_503(state, disease, weeks, district=None):
    """Run the Prophet forecast, or answer 503 with the real scores.

    A 503 here is honest: it means Prophet is not installed, so no
    numbers are invented. The reply still carries the stored test
    scores, so the dashboard can show those instead.
    """
    weekly = db.weekly_series(state, disease, district)
    if weekly.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No data for {disease} in {state}"
                   + (f", {district}" if district else "")
                   + ". Check the spelling — disease names in the file "
                     "are e.g. Dengue, Malaria, Cholera.",
        )
    thin = _too_thin_to_forecast(state, disease, district)
    if thin:
        raise HTTPException(status_code=400, detail=thin)
    if not PROPHET_AVAILABLE:
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Prophet is not installed on this machine, so "
                          "a live forecast cannot be made. Install it "
                          "with: pip install prophet — then restart the "
                          "server. No forecast numbers are shown here "
                          "because inventing them would be wrong.",
                "state": state,
                "disease": disease,
                "stored_scores": _backtest_for(state, disease),
            },
        )
    try:
        rows, trained_on = get_forecast(weekly, state, disease, weeks, district)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return rows, trained_on, weekly


@app.get("/", response_model=HealthResponse)
def health():
    """Health check: is the server up, and is Postgres reachable?

    503 when the database is down — the server refuses to start
    without Postgres (see the startup event), so a 503 here means
    the connection was lost after startup. When Postgres is up
    the reply reports database_mode "postgres".
    """
    try:
        db.ensure_connected()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return HealthResponse(
        project="AI-Powered Epidemic Outbreak & Syndromic Trend Tracker",
        status="ok",
        database_mode=db.mode,
        prophet_installed=PROPHET_AVAILABLE,
        note="Reading the Day 3 Postgres + TimescaleDB database.",
    )


@app.get("/forecast", response_model=ForecastResponse)
def forecast(
    state: str = Query("Maharashtra", description="State, e.g. Maharashtra"),
    district: str = Query("", description="District, or empty for the whole state"),
    disease: str = Query("Dengue", description="Disease, e.g. Dengue"),
    weeks: int = Query(4, ge=1, le=20, description="How many weeks to forecast"),
):
    """Prophet forecast for the next `weeks` weeks.

    Prophet is fitted once (train = all weeks up to end of 2021,
    same as Day 1) and cached. For Maharashtra dengue the first 4
    forecast weeks are 2022-01-03 to 2022-01-24, and the numbers
    match the Day 1 notebook (2022 MAE 5.9). A negative forecast
    means "about zero cases" — Prophet does that in quiet weeks.
    """
    result = _forecast_or_503(state, disease, weeks, district or None)
    if isinstance(result, JSONResponse):
        return result
    rows, trained_on, _weekly = result
    return ForecastResponse(
        state=state,
        district=district or None,
        disease=disease,
        model="prophet",
        trained_on=trained_on,
        forecast_weeks=[ForecastWeek(**r) for r in rows],
        backtest=_backtest_for(state, disease),
        note=(
            "Prophet, fitted once and cached. Same settings as Day 1: "
            "yearly seasonality on, weekly/daily off. Negative "
            "forecasts mean about zero cases."
        ),
    )


@app.get("/trend", response_model=TrendResponse)
def trend(
    state: str = Query("Maharashtra"),
    district: str = Query(""),
    disease: str = Query("Dengue"),
    weeks: int = Query(52, ge=1, description="How many recent weeks to return"),
):
    """Weekly cases so far — the most recent `weeks` weeks, oldest first."""
    series = db.weekly_series(state, disease, district or None)
    if series.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No data for {disease} in {state}."
        )
    recent = series.tail(weeks)
    return TrendResponse(
        state=state,
        district=district or None,
        disease=disease,
        weeks_returned=len(recent),
        weeks_available=len(series),
        total_cases=int(series["y"].sum()),
        weeks=[
            TrendWeek(date=str(d.date()), cases=int(c))
            for d, c in zip(recent["ds"], recent["y"])
        ],
    )


@app.get("/beds", response_model=BedsResponse)
def beds(
    state: str = Query("Maharashtra"),
    disease: str = Query("Dengue"),
    district: str = Query("",
                          description="District for a district-bed estimate, "
                                      "or empty for the state total only"),
    district_facility_share: float = Query(
        None, ge=0, le=1,
        description="Fraction 0-1 of the state's facilities in this "
                    "district. REQUIRED for a district estimate — we have "
                    "no district facility-count file, so the caller must "
                    "supply the share and say where it came from."),
):
    """Total beds vs beds needed from the forecast.

    Beds needed = forecast cases in the next 4 weeks x 10%.
    The 10% is an ASSUMPTION (about 1 in 10 dengue cases needs a
    hospital bed) — no file we have measures it. Bed totals are
    from "Health Dynamics of India 2022-23" (MoHFW, 31.03.2023).
    There is no live "beds free now" number anywhere — the HMIS
    2010-11 file has no bed counts at all.

    District beds: NOT measured anywhere. If `district` is given
    WITHOUT a share, the reply returns the state total only and
    says district beds are not measured. If a share IS given, the
    reply returns district beds = state beds x share, labelled
    as an estimate apportioned from the state total, not measured.
    """
    total_beds = BED_TOTALS.get(state)
    if total_beds is None:
        known = ", ".join(sorted(BED_TOTALS))
        raise HTTPException(
            status_code=404,
            detail=f"No verified bed total for {state}. Known states: {known}. "
                   "Add a state only with a real published source.",
        )
    district_beds = None
    district_basis = None
    if district:
        if district_facility_share is None:
            district_basis = (
                f"District beds for {district} are NOT measured — no "
                "file we have gives beds by district. Only the state "
                "total above is real. Supply district_facility_share "
                "(0-1, with its source) to get an apportioned estimate."
            )
        else:
            try:
                district_beds = apportion_district_beds(
                    total_beds, district_facility_share)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            district_basis = (
                f"Estimate, apportioned from state total: {district} "
                f"beds = {total_beds} x {district_facility_share} "
                "(the supplied share of the state's facilities). "
                "NOT measured — no district bed-count source exists."
            )
    try:
        result = _forecast_or_503(state, disease, 4)
    except HTTPException as exc:
        # No forecast: either there is no data for this "state" at all
        # (e.g. India as a whole — forecasts are per state), or the
        # data is too thin to forecast honestly (400). Say which one
        # it is — the bed total above is still real either way.
        if exc.status_code == 400:
            reason = str(exc.detail)
        else:
            reason = (
                f"No {disease} forecast exists for {state} as a whole — "
                "forecasts are made per state (e.g. Maharashtra). "
                "Pick a state for beds needed."
            )
        return BedsResponse(
            state=state,
            district=district or None,
            disease=disease,
            total_beds=total_beds,
            bed_source="Health Dynamics of India 2022-23 (MoHFW), as on 31.03.2023",
            forecast_cases_next_4_weeks=None,
            hospitalisation_rate_assumption=HOSPITALISATION_RATE_DENGUE,
            beds_needed=None,
            beds_free_after_need=None,
            district_facility_share=district_facility_share,
            district_beds_estimate=district_beds,
            district_beds_basis=district_basis,
            note=(
                reason + " Beds needed cannot be calculated without a "
                "forecast, so no number is invented. The bed total "
                "above is real."
            ),
        )
    if isinstance(result, JSONResponse):
        # Prophet missing: say so honestly, still give the bed total.
        return BedsResponse(
            state=state,
            district=district or None,
            disease=disease,
            total_beds=total_beds,
            bed_source="Health Dynamics of India 2022-23 (MoHFW), as on 31.03.2023",
            forecast_cases_next_4_weeks=None,
            hospitalisation_rate_assumption=HOSPITALISATION_RATE_DENGUE,
            beds_needed=None,
            beds_free_after_need=None,
            district_facility_share=district_facility_share,
            district_beds_estimate=district_beds,
            district_beds_basis=district_basis,
            note=(
                "Prophet is not installed, so beds needed cannot be "
                "calculated — no forecast, no invented number. Install "
                "prophet and restart. Bed total above is real."
            ),
        )
    rows, _trained_on, _weekly = result
    forecast_total = sum(max(r["predicted_cases"], 0) for r in rows)
    beds_needed = forecast_total * HOSPITALISATION_RATE_DENGUE
    return BedsResponse(
        state=state,
        district=district or None,
        disease=disease,
        total_beds=total_beds,
        bed_source="Health Dynamics of India 2022-23 (MoHFW), as on 31.03.2023",
        forecast_cases_next_4_weeks=round(forecast_total, 1),
        hospitalisation_rate_assumption=HOSPITALISATION_RATE_DENGUE,
        beds_needed=round(beds_needed, 1),
        beds_free_after_need=int(total_beds - beds_needed),
        district_facility_share=district_facility_share,
        district_beds_estimate=district_beds,
        district_beds_basis=district_basis,
        note=(
            "Beds needed = forecast cases (next 4 weeks, Prophet) x 10%. "
            "The 10% is an assumption, not a measured rate. The HMIS "
            "2010-11 file has no bed counts and no districts. No live "
            "bed-availability source exists, so this is beds needed vs "
            "TOTAL beds, not beds free right now."
            + (f" {district_basis}" if district_basis else "")
        ),
    )


@app.get("/alerts", response_model=list[AlertItem])
def list_alerts(
    state: str = Query("", description="Filter by state, or empty for all"),
    disease: str = Query("", description="Filter by disease, or empty for all"),
):
    """Surge alerts, newest first. Starts empty — no alert is invented."""
    return [AlertItem(**a) for a in db.list_alerts(state or None, disease or None)]


@app.get("/alerts/xgboost-check", response_model=XGBoostCheckResponse)
def xgboost_alert_check(
    state: str = Query("Maharashtra"),
    disease: str = Query("Dengue"),
    district: str = Query("", description="District, or empty for the whole state"),
):
    """Observed-surge check on the latest real week + XGBoost/SHAP reasons.

    Rule: alert when the latest real week has more than 2x the
    average cases of the 4 weeks before it. The XGBoost model
    (Day 2, verified) predicts that same latest week from past
    weeks only, and SHAP says which past-week facts drove that
    prediction. The alert is raised by the OBSERVED cases, not
    by the XGBoost prediction — the model is a second opinion,
    and its prediction is shown next to the actual even when it
    is wrong. Every alert raised here carries a plain-language
    `reason` string.
    """
    weekly = db.weekly_features(state, disease, district or None)
    if weekly.empty:
        raise HTTPException(
            status_code=404,
            detail=f"No data for {disease} in {state}."
        )
    try:
        result = xgboost_check(weekly)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return XGBoostCheckResponse(state=state, disease=disease, **result)


@app.post("/alerts/check", response_model=AlertCheckResponse)
def check_alert(
    state: str = Query("Maharashtra"),
    disease: str = Query("Dengue"),
    user=Depends(require_permission("alerts:check")),
):
    """Check the forecast against the alert rule, and save an alert if crossed.

    Rule: alert when the biggest forecast week is more than 2x the
    average of the last 4 real weeks. When it crosses, one row is
    written to the Postgres alerts table.

    A second check also runs on the latest REAL week (observed
    surge: latest week > 2x the average of the 4 weeks before it),
    with the XGBoost model + SHAP reasons. If the forecast rule
    did not cross but the observed surge did, that alert is saved
    instead, with its plain-language reason. Either way the reply
    carries the XGBoost check, so the dashboard can show why.
    """
    result = _forecast_or_503(state, disease, 4)
    if isinstance(result, JSONResponse):
        return result
    rows, _trained_on, weekly = result
    recent_avg = float(weekly.tail(4)["y"].mean())
    threshold = round(ALERT_MULTIPLIER * recent_avg, 1)
    biggest = max(r["predicted_cases"] for r in rows)
    rule = (
        f"Alert when the biggest forecast week > {ALERT_MULTIPLIER}x "
        f"the average of the last 4 real weeks "
        f"({recent_avg:.1f} cases/week, so threshold = {threshold})."
    )
    raised = biggest > threshold
    saved = None
    if raised:
        alert_date = max(rows, key=lambda r: r["predicted_cases"])["date"]
        saved = db.save_alert({
            "state": state,
            "district": None,
            "disease": disease,
            "alert_date": alert_date,
            "forecast_cases": biggest,
            "threshold": threshold,
            "message": (
                f"Surge alert: {disease} forecast in {state} reaches "
                f"{biggest} cases in the week of {alert_date}, above the "
                f"threshold of {threshold} (2x the last-4-week average "
                f"of {recent_avg:.1f})."
            ),
            "reason": (
                f"Biggest forecast week ({biggest} cases, week of "
                f"{alert_date}) is above the threshold of {threshold} "
                f"(2x the last-4-week average of {recent_avg:.1f})."
            ),
        })

    # Second opinion: observed surge on the latest real week.
    xgb_result = None
    try:
        xgb_result = xgboost_check(db.weekly_features(state, disease))
    except (ValueError, ImportError):
        xgb_result = None  # XGBoost/SHAP unavailable: forecast check still stands
    if not raised and xgb_result is not None and xgb_result["alert_raised"]:
        surge = xgb_result["observed_surge"]
        saved = db.save_alert({
            "state": state,
            "district": None,
            "disease": disease,
            "alert_date": surge["latest_date"],
            "forecast_cases": surge["latest_cases"],
            "threshold": surge["threshold"],
            "message": (
                f"Surge alert: {disease} in {state} reached "
                f"{surge['latest_cases']:.0f} cases in the week of "
                f"{surge['latest_date']}, above the threshold of "
                f"{surge['threshold']} (2x the prior-4-week average "
                f"of {surge['prior_4_week_average']})."
            ),
            "reason": xgb_result["reason"],
        })
        raised = True
    # Delivery (Dec 2026, alert_notify.py): the saved alert is
    # notified through the SHARED gate — mail to every
    # health-authority user + SMS for Urgent — exactly like the
    # v2 alert paths. Before this, email was "not wired"
    # (not_configured, nothing sent) and SMS went only in mock
    # mode via the old sms.py. A failed mail/SMS setup never
    # stops the alert itself being saved.
    # NOTE: nothing here auto-marks an alert as test data. The
    # old code marked every alert TEST when an ingested CSV file
    # existed; that file no longer exists (Postgres is the only
    # store). Test weeks must be flagged by the loader / test
    # flow that loads them — until then an alert is reported as
    # real data, and test data must not be loaded into the live
    # database.
    delivery_status = None
    if saved is not None:
        # Level from the surge ratio, same multiples as the
        # clinic rule: >= 5x the recent average -> Urgent,
        # otherwise Warning (it already crossed the 2x rule).
        _ratio = (float(saved.get("forecast_cases") or 0)
                  / recent_avg) if recent_avg else 99.0
        _level = "Urgent" if _ratio >= 5 else "Warning"
        _v2_alert = {
            "id": saved.get("id"),
            "district_name": saved.get("district") or state,
            "state_ut": state, "disease": disease,
            "period_start": str(saved.get("alert_date")),
            "period_end": str(saved.get("alert_date")),
            "level": _level, "status": "new",
            "plain_reason": saved.get("reason") or saved.get("message", ""),
            "counts_json": {"cases_today": saved.get("forecast_cases"),
                            "threshold": saved.get("threshold")},
            "data_dates": str(saved.get("alert_date")),
            "source": "legacy", "is_test": bool(saved.get("is_test")),
        }
        from alert_notify import legacy_delivery_status, notify_alert
        _user_store = None
        try:
            _user_store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        except Exception:
            _user_store = None
        _notification = notify_alert(
            _v2_alert, user_store=_user_store,
            outbox=globals().get("_alert_outbox"),
            config=globals().get("_sending_config"))
        delivery_status = legacy_delivery_status(_v2_alert, _notification)
    else:
        delivery_status = {
            "alert_id": None, "state": state, "disease": disease,
            "is_test": False,
            "channels": {
                "dashboard": {"status": "sent",
                              "note": "No alert raised, nothing to deliver."},
                "email": {"status": "not_configured",
                          "note": "No alert raised, so no email was sent."},
                "sms": {"status": "not_configured",
                        "note": "No alert raised, so no SMS was sent."},
            },
        }
    return AlertCheckResponse(
        state=state,
        disease=disease,
        rule=rule,
        recent_4_week_average=round(recent_avg, 1),
        threshold=threshold,
        forecast_next_4_weeks=[ForecastWeek(**r) for r in rows],
        alert_raised=raised,
        alert=AlertItem(**saved) if saved else None,
        xgboost_check=(
            XGBoostCheckResponse(state=state, disease=disease, **xgb_result)
            if xgb_result is not None else None
        ),
        delivery_status=delivery_status,
        note=(
            "An alert row is written only when a rule is crossed — "
            "either the forecast rule or the observed-surge rule. "
            "Checking twice with the same data writes two rows — "
            "that is a known rough edge, fix on Day 5 if it matters. "
            "The XGBoost check is a second opinion on the latest "
            "real week; it never invents an alert on its own."
        ),
    )


@app.post("/ingest", response_model=IngestResponse)
async def ingest(
    file: UploadFile = File(...),
    is_test: bool = Query(
        default=False,
        description=("TEST upload: rows are stored with is_test=true and "
                     "never appear in live views or alerts. Default false.")),
    user=Depends(require_permission("ingest")),
):
    """Upload a new weekly CSV (same format as epiclim_clean.csv).

    Validates every row (Mondays only, no future dates, cases >= 0;
    see ingest.py). Good rows are loaded; bad rows are listed in
    `rows_rejected` with reasons. Rows are inserted into the
    Postgres disease_reports table — there is no CSV fallback and the
    source file epiclim_clean.csv is never touched (CSV is loader
    input only, handled by the loader elsewhere). The forecast
    cache is cleared so forecasts refit.
    Returns 400 with a clear error if the file itself is bad
    (missing columns, unreadable, or zero valid rows).
    """
    content = await file.read()
    try:
        valid, rejected = validate_upload(content, today=date.today())
    except IngestFileError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    stored = db.ingest_rows(valid, is_test=is_test)
    clear_forecast_cache()
    return IngestResponse(
        rows_added=stored["rows_added"],
        rows_rejected=rejected,
        new_latest_date=stored["new_latest_date"],
        states=stored["states"],
        districts=stored["districts"],
        database_mode=db.mode,
        stored_in="disease_reports table (Postgres)",
        note=(
            "Rows were loaded as uploaded — duplicates are NOT "
            "removed (the source file itself has duplicates). "
            "Rows went to the Postgres disease_reports table; "
            "epiclim_clean.csv was not changed. "
            + ("TEST upload: is_test=true, excluded from live views "
               "and alerts." if is_test else
               "Live upload: is_test=false.")
        ),
    )


@app.get("/models", response_model=list[ModelRun])
def model_runs():
    """The 4 real model test scores (Prophet vs XGBoost, 2021 and 2022)."""
    return [ModelRun(**r) for r in db.model_runs()]


@app.get("/states", response_model=list[StateTotal])
def states(disease: str = Query("Dengue")):
    """Real per-state totals for one disease, biggest first.

    Powers the dashboard's state picker and 'Other states' table.
    `can_forecast` is False when the state has fewer than
    MIN_ROWS_TO_FORECAST raw reports — the dashboard then says
    'too little data to forecast' instead of showing a forecast.
    """
    return [
        StateTotal(
            **row,
            can_forecast=row["rows"] >= MIN_ROWS_TO_FORECAST,
        )
        for row in db.state_totals(disease)
    ]


@app.get("/districts", response_model=list[DistrictTotal])
def districts(
    state: str = Query(..., description="State, e.g. Maharashtra"),
    disease: str = Query("Dengue"),
):
    """Real per-district totals for one state+disease, ranked by cases.

    Powers the dashboard's district table for ANY state — the old
    frontend only knew Maharashtra district names from a fixed list.
    """
    return [DistrictTotal(**row) for row in db.district_totals(state, disease)]


@app.get("/nipah/clusters", response_model=list[NipahCluster])
def nipah_clusters():
    """The flagged AES clusters (Day 6 Nipah early-warning rule).

    Same rule as build/nipah/nipah_aes_detection.py, run live on the
    data: a district-week flags when AES cases jump above the
    previous-8-week baseline. A flag means INVESTIGATE, not Nipah
    confirmed. Newest first. 44 clusters across 17 districts on the
    current file (2009–2022)."""
    return [NipahCluster(**row) for row in db.aes_clusters()]


# --- Stage 2-6 integration (25 Dec 2026) ----------------------------------
# Wires the Stage 2-6 modules into this app. Legacy routes above are
# untouched. Auth v2 (Postgres users, auth_users.py) is the real login
# now; the older /auth/* routes from auth.py (JSON user store) are kept
# for compatibility and must be removed before a real pilot — see
# docs/HARDENING.md and docs/PROGRESS.md.
#
# Known gaps, stated plainly (do not ship past these without fixing):
# * The clinic router's caller check is still the X-Facility-Id
#   placeholder from clinic.py — replace with auth_users before
#   exposing it publicly.
# * /api/v2/beds reads hospital-reported free beds from bed_reports
#   (migration 009); TEST reports are excluded from live views.
#   No assumed hospitalisation rate is presented as fact.
# * The forecast2 model is trained from the Postgres table (never
#   from a CSV file) and cached in memory keyed by as_of date.

from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer as _HTTPBearer

try:
    from alerts_api import create_alerts_router as _create_alerts_router
    from alerts_engine import PostgresAlertStore as _PostgresAlertStore
    from bed_reports import PostgresBedStore as _PostgresBedStore
    from bed_reports import create_bed_reports_router as _create_bed_reports_router
    from auth_users import (
        PostgresUserStore as _PostgresUserStore,
        User as _AuthUser,
        decode_token as _auth_decode_token,
        get_current_user as _auth_get_current_user,
        login as _auth_login,
        register_user as _auth_register,
        require_role as _auth_require_role,
    )
    from clinic import PostgresClinicStore as _PostgresClinicStore, make_clinic_router as _make_clinic_router
    from sse import EventBus as _EventBus, make_events_router as _make_events_router
    from sms_provider import InMemoryOutbox as _InMemoryOutbox, SendingConfig as _SendingConfig
    import forecast2 as _forecast2
    _V2_AVAILABLE = True
except Exception as _v2_err:  # noqa: BLE001 - wiring must not break legacy routes
    _logging.getLogger("epidemic-tracker").warning(
        "Stage 2-6 wiring unavailable: %s", _v2_err)
    _V2_AVAILABLE = False

if _V2_AVAILABLE:
    _event_bus = _EventBus()
    _alert_outbox = _InMemoryOutbox()
    _sending_config = _SendingConfig()
    _forecast_cache: dict = {}
    # One training at a time: HistGradientBoosting trains in a
    # threadpool thread per request, and concurrent trainings (two
    # browser tabs + a curl) killed the server process with no
    # traceback (suspected OOM on the small sandbox VM, 25 Dec 2026).
    # The lock makes later callers wait for the first training
    # instead of each training its own model. It also serialises
    # the shared-DB-connection read in _forecast_reports_from_db —
    # one psycopg2 connection must not be used from two threads.
    _forecast_lock = threading.Lock()

    def _v2_caller(
        creds: HTTPAuthorizationCredentials = Depends(_HTTPBearer(auto_error=False)),
    ):
        """Real JWT caller for the v2 alerts router (replaces the
        query-param placeholder in alerts_api.get_caller)."""
        if creds is None:
            raise HTTPException(status_code=401, detail="Login required.")
        try:
            user = _auth_get_current_user(creds.credentials)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return {"role": user["role"], "district": user.get("district"),
                "state": user.get("state_ut"), "username": user["email"]}

    class _LazyAlertStore:
        """Postgres alert store that connects on first use, not at
        import time — `import main` must still succeed when Postgres
        is down (the startup event is what refuses to serve then)."""

        def __init__(self):
            self._store = None

        def _get(self):
            if self._store is None:
                self._store = _PostgresAlertStore(db.ensure_connected())
            return self._store

        def __getattr__(self, name):
            return getattr(self._get(), name)

    def _health_authority_emails():
        """Alert-email addresses of every health-authority user,
        read live from the users table (see email_provider).
        A failure here returns [] — the bed-alert path still
        emails the district recipients, so a broken users lookup
        never stops an alert."""
        try:
            from email_provider import get_alert_email_recipients as _ha
            return _ha(user_store=_PostgresUserStore(
                os.environ.get("DATABASE_URL", "")))
        except Exception:  # noqa: BLE001 - alert must not depend on this
            return []

    class _LazyUserStore:
        """Postgres user store that connects on first use, not at
        import time — `import main` must still succeed when
        DATABASE_URL is unset (the startup event is what refuses
        to serve then). Only list_users() /
        list_health_authority_emails() are used, by the alert
        notifier, to resolve health-authority email recipients."""

        def list_users(self):
            return _PostgresUserStore(
                os.environ.get("DATABASE_URL", "")).list_users()

        def list_health_authority_emails(self):
            return _PostgresUserStore(
                os.environ.get("DATABASE_URL", "")).list_health_authority_emails()

    _user_store = _LazyUserStore()
    app.include_router(
        _create_alerts_router(_LazyAlertStore(), _alert_outbox,
                              _sending_config, caller_dep=_v2_caller,
                              user_store=_user_store))
    app.include_router(
        _create_bed_reports_router(
            _PostgresBedStore(os.environ.get("DATABASE_URL", "")),
            alert_store=_LazyAlertStore(), outbox=_alert_outbox,
            config=_sending_config, caller_dep=_v2_caller,
            health_authority_emails=_health_authority_emails))
    app.include_router(
        _make_clinic_router(
            _PostgresClinicStore(os.environ.get("DATABASE_URL", "")),
            publish=_event_bus.publish,
            db_url=os.environ.get("DATABASE_URL", ""),
            alert_store=_LazyAlertStore(), outbox=_alert_outbox,
            config=_sending_config, user_store=_user_store))
    app.include_router(_make_events_router(_event_bus))
    # Title-fulfilment endpoints (26 Dec 2026): syndromes,
    # syndromic trends, outbreak timeline, forecast reasons.
    # Separate module so this wiring stays small.
    from title_features import create_title_router as _create_title_router
    app.include_router(_create_title_router(db))

    class _LoginIn(BaseModel):
        email: str
        password: str

    class _RegisterIn(BaseModel):
        email: str
        name: str
        password: str
        role: str
        district: str | None = None
        state_ut: str | None = None

    @app.post("/auth/v2/login")
    def auth_v2_login(body: _LoginIn, request: Request):
        """Postgres-backed login (auth_users.py). Issues a JWT."""
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        ip = request.client.host if request.client else None
        try:
            token, public = _auth_login(store, body.email, body.password, ip=ip)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return {"access_token": token, "token_type": "bearer", "user": public}

    @app.get("/auth/v2/users")
    def auth_v2_list_users(caller: dict = Depends(_auth_require_role("admin"))):
        """List users (public fields only, never password hashes).
        Admin only. Added Dec 2026 so the Admin screen can show
        real accounts instead of saying no endpoint exists."""
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        return {"users": store.list_users(), "count": store.count_users()}

    @app.post("/auth/v2/register", status_code=201)
    def auth_v2_register(body: _RegisterIn,
                         caller: dict = Depends(_auth_require_role("admin"))):
        """Create a user. Admin only (enforced by the dependency and
        again inside auth_users.register_user)."""
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        admin = _AuthUser(email=caller["email"], name=caller.get("name", ""),
                          password_hash="", role="admin",
                          district=caller.get("district"),
                          state_ut=caller.get("state_ut"))
        try:
            user = _auth_register(store, admin=admin, email=body.email,
                                  name=body.name, password=body.password,
                                  role=body.role, district=body.district,
                                  state_ut=body.state_ut)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"id": user.id, "email": user.email, "name": user.name,
                "role": user.role, "district": user.district,
                "state_ut": user.state_ut}

    class _UserUpdateIn(BaseModel):
        role: str | None = None
        district: str | None = None
        state_ut: str | None = None
        active: bool | None = None
        email_opt_out: bool | None = None

    @app.put("/auth/v2/users/{email}")
    def auth_v2_update_user(email: str, body: _UserUpdateIn,
                            caller: dict = Depends(_auth_require_role("admin"))):
        """Update a user (admin only): role, scope, active flag,
        or alert-email opt-out. A role change takes effect on the
        NEXT alert — changing a role to viewer stops alert emails,
        changing it to a health-authority role starts them — because
        recipients are computed at send time from the users table.
        Opting out stops alert emails only; it never deactivates
        the account."""
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        try:
            updated = store.update_user(
                email, role=body.role, district=body.district,
                state_ut=body.state_ut, active=body.active,
                email_opt_out=body.email_opt_out)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return updated

    @app.post("/auth/v2/users/{email}/email-opt-out")
    def auth_v2_user_email_opt_out(email: str, body: _UserUpdateIn,
                                   caller: dict = Depends(_auth_require_role("admin"))):
        """Opt a user out of (or back into) alert emails. Admin
        only. ``{"email_opt_out": true}`` stops alert emails for
        that user from the next alert onwards; false turns them
        back on. The account stays active either way."""
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        opted_out = True if body.email_opt_out is None else body.email_opt_out
        try:
            return store.set_email_opt_out(email, opted_out)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/auth/v2/alert-recipients")
    def auth_v2_alert_recipients(caller: dict = Depends(_auth_require_role("admin"))):
        """Who gets alert emails right now (admin only): every
        health-authority user, plus the ALERT_EMAIL_TO admin copy.
        Addresses are MASKED here (v***@gmail.com) — the full list
        is never shown in an API response. Count + roles + who was
        skipped and why are included, so an admin can check the
        list is right before an alert goes out."""
        from email_provider import (
            mask_email as _mask_email,
            resolve_health_authority_email_recipients as _resolve,
        )
        store = _PostgresUserStore(os.environ.get("DATABASE_URL", ""))
        env_copy = (os.environ.get("ALERT_EMAIL_TO") or "").strip()
        recipients, skipped = _resolve(
            store.list_users(),
            extra_emails=[env_copy] if env_copy else None)
        return {"recipient_count": len(recipients),
                "recipients_masked": [_mask_email(r) for r in recipients],
                "roles": ["admin", "state_officer", "district_officer",
                          "clinic_staff"],
                "skipped": skipped,
                "env_admin_copy": _mask_email(env_copy) if env_copy else None,
                "note": ("Anyone who joins with a health-authority role gets "
                         "alert emails from the next alert onwards. viewer never "
                         "gets them; inactive accounts and opted-out users do not.")}

    @app.get("/health")
    def health_check():
        """Health check (Stage 6 contract): 200 when Postgres answers,
        503 when it does not. No auth, no rate limit."""
        try:
            conn = db.ensure_connected()
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            return {"status": "ok", "database": "up"}
        except Exception as exc:  # noqa: BLE001 - health must report, not raise
            return JSONResponse(status_code=503,
                                content={"status": "degraded",
                                         "database": "down",
                                         "detail": str(exc)})

    def _forecast_reports_from_db():
        """Load reported outbreak rows from Postgres in the shape
        forecast2.load_reports returns (never from a CSV file)."""
        import pandas as _pd
        conn = db.ensure_connected()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT dr.report_date, d.state_ut, d.district_original, "
                "dr.disease, dr.cases, dr.deaths "
                "FROM disease_reports dr JOIN districts d "
                "ON dr.district_id = d.id WHERE dr.is_test = FALSE "
                "AND dr.cases > 0 ORDER BY dr.report_date")
            rows = cur.fetchall()
        df = _pd.DataFrame(rows, columns=["week", "state_ut", "district",
                                          "disease", "cases", "deaths"])
        df["week"] = _pd.to_datetime(df["week"])
        df["pair"] = (df["state_ut"] + "|" + df["district"]
                      + "|" + df["disease"])
        return df

    def _db_forecast_as_of():
        """Cheap freshness check: latest report date + row count.

        One aggregate query over disease_reports (8,984 rows) — no
        full load, no pandas, no training. Used to decide whether
        the in-memory cache is still fresh.
        """
        conn = db.ensure_connected()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT MAX(report_date), COUNT(*) FROM disease_reports "
                "WHERE is_test = FALSE AND cases > 0")
            mx, n = cur.fetchone()
        return (str(mx)[:10] if mx else None), int(n or 0)

    def _ensure_forecast_cache():
        """Serve the Stage 2 forecast, cached by as_of date.

        Render free-tier fix (27 Dec 2026): this function used to
        TRAIN the HGB model on every cold call — measured peak
        1,031 MB RSS (1,262,588-row feature frame, 687 MB, plus a
        300-iteration fit), over twice Render's 512 MB limit, so
        every /api/v2/risk-map and /forecast2 call was OOM-killed
        (502) and the map stayed grey. Training is a one-off,
        deterministic computation on static data, so it now happens
        OFFLINE (scripts/precompute_forecast.py) and the exact
        probabilities + reasons ship as
        build/backend/data/forecast_hgb_v1.json. This function loads
        that file (1 MB, milliseconds) and NEVER trains on a
        request. If the database has newer data than the file, the
        file is still served but labelled stale in the response
        note — a stale map is honest, a crashed backend is not.
        If no precomputed file exists at all, returns None and the
        endpoints answer "not_computed" instead of crashing.
        Returns the as_of key, or None when there are no reports.
        """
        # The whole body runs under the lock: the DB read uses the
        # shared psycopg2 connection, which must not be used from
        # two threads at once.
        with _forecast_lock:
            as_of, n_rows = _db_forecast_as_of()
            if as_of is None:
                return None
            cached = _forecast_cache.get("as_of")
            if cached == as_of and "forecasts" in _forecast_cache:
                return as_of
            forecasts, meta = _forecast2.load_precomputed_forecast()
            if forecasts is None:
                return None
            stale = (meta.get("as_of_date") != as_of
                     or meta.get("n_reported_rows") not in (None, n_rows))
            _forecast_cache.clear()
            _forecast_cache.update({
                "as_of": as_of,
                "forecasts": forecasts,
                "computation": "precomputed",
                "precomputed_as_of": meta.get("as_of_date"),
                "stale": bool(stale),
            })
        return as_of

    def _forecast_note():
        """Honest note for /forecast2 and /api/v2/risk-map.

        Says how the numbers were produced and whether they are
        stale — the precomputed file's as_of when the database is
        newer than it. Shape of the responses is unchanged.
        """
        if _forecast_cache.get("computation") != "precomputed":
            return None
        pre_as_of = _forecast_cache.get("precomputed_as_of")
        if _forecast_cache.get("stale"):
            return (f"Precomputed forecast, model hgb_outbreak_prob_v1, "
                    f"as of {pre_as_of} — the database has newer data, "
                    f"so these probabilities are stale; re-run "
                    f"scripts/precompute_forecast.py and redeploy. "
                    f"Pooled PR-AUC 0.048 — low skill: investigate, do "
                    f"not treat as confirmed.")
        return (f"Precomputed forecast, model hgb_outbreak_prob_v1, "
                f"as of {pre_as_of} (exact output of the full v1 "
                f"training; see docs/FORECAST-RESULTS.md). Pooled "
                f"PR-AUC 0.048 — low skill: investigate, do not treat "
                f"as confirmed.")

    @app.get("/forecast2")
    def forecast2_endpoint(state: str | None = Query(default=None),
                           top: int = Query(default=20, ge=1, le=200)):
        """Outbreak probability in the next 2 weeks (Stage 2 model
        hgb_outbreak_prob_v1). Trained from the Postgres table, cached
        by as_of date. Always carries as_of_date + source; old
        forecasts are never re-served as current."""
        key = _ensure_forecast_cache()
        if key is None:
            return {"as_of_date": None, "source": _forecast2.SOURCE_LABEL,
                    "model": _forecast2.MODEL_NAME,
                    "horizon_weeks": _forecast2.HORIZON_WEEKS,
                    "note": "No reports in the database yet — load data first.",
                    "forecasts": []}
        forecasts = _forecast_cache["forecasts"]
        out = forecasts.copy()
        if state:
            out = out[out["state_ut"] == state]
        out = out.head(top)
        return {"as_of_date": key,
                "source": _forecast2.SOURCE_LABEL,
                "model": _forecast2.MODEL_NAME,
                "horizon_weeks": _forecast2.HORIZON_WEEKS,
                "note": (_forecast_note() or
                         ("Probability of a REPORTED outbreak in the next "
                          "2 weeks. Pooled PR-AUC 0.048, precision@20 0.087 — "
                          "see docs/FORECAST-RESULTS.md.")),
                "forecasts": [
                    {"district_id": _forecast2.district_id(r.state_ut, r.district),
                     "state_ut": r.state_ut, "district": r.district,
                     "disease": r.disease,
                     "probability": round(float(r.probability), 4),
                     "reasons": list(r.reasons),
                     "forecast_date": str(r.forecast_date)[:10],
                     "horizon_weeks": int(r.horizon_weeks),
                     "as_of_date": str(r.as_of_date)[:10],
                     "source": r.source}
                    for r in out.itertuples()]}

    @app.post("/alerts/v2/check-forecast")
    def check_forecast_alerts(caller: dict = Depends(_auth_require_role("admin"))):
        """Forecast-surge check (admin only): read the cached Stage 2
        forecast and raise one alert per district + disease whose
        outbreak probability is above the alert threshold.

        Threshold: the forecast_risk row in alert_rules (default
        0.10 — the risk-map "higher" cut; see docs/ALERTS.md). It
        is an admin-editable default, NOT a backtest-optimised
        threshold. Warning at >= threshold, Urgent at >= 0.20.
        Alerts are real-data alerts (is_test False — the forecast
        is trained on real EpiClim reports), but sending stays in
        test mode unless live SMS/email is configured, exactly as
        for every other alert. One open alert per district +
        disease + as_of week; a repeat check updates it.
        """
        from alerts_engine import evaluate_forecast_trigger as _eval_fc
        from alerts_engine import upsert_alert as _upsert
        key = _ensure_forecast_cache()
        if key is None:
            return {"as_of_date": None, "threshold": None, "checked": 0,
                    "alerts": [], "note": "No reports in the database yet."}
        if _forecast_cache.get("stale"):
            # Never raise real alerts from a stale precomputed
            # forecast: the probabilities describe older data than
            # the database holds. Retrain offline first.
            return {"as_of_date": key, "threshold": None, "checked": 0,
                    "alerts": [],
                    "note": ("Forecast is a stale precomputed file "
                             f"(as of {_forecast_cache.get('precomputed_as_of')}); "
                             "re-run scripts/precompute_forecast.py and "
                             "redeploy before raising forecast alerts.")}
        conn = db.ensure_connected()
        with conn.cursor() as cur:
            cur.execute("SELECT threshold FROM alert_rules WHERE trigger_type = 'forecast_risk'"
                        " AND enabled = TRUE ORDER BY id LIMIT 1")
            row = cur.fetchone()
        try:
            threshold = float(row[0]) if row else 0.10
        except (TypeError, ValueError):
            threshold = 0.10
        store = _PostgresAlertStore(conn)
        created = []
        forecasts = _forecast_cache["forecasts"]
        for r in forecasts.itertuples():
            p = float(r.probability)
            if p < threshold:
                continue
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id FROM districts WHERE lower(state_ut) = lower(%s)"
                    " AND lower(district_original) = lower(%s) ORDER BY id LIMIT 1",
                    (r.state_ut, r.district))
                drow = cur.fetchone()
            if drow is None:
                continue
            ev = _eval_fc(p, threshold=threshold, urgent_prob=0.20)
            reason = (f"Forecast outbreak probability {p:.2f} for {r.disease} "
                      f"in {r.district}, {r.state_ut} is above the alert "
                      f"threshold {threshold:.2f} ({ev['level']} level). "
                      f"As of {key}; model hgb_outbreak_prob_v1, pooled "
                      f"PR-AUC 0.048 — low skill: investigate, do not treat "
                      f"as confirmed. Threshold is the risk-map 'higher' "
                      f"cut, not a backtest-optimised value.")
            alert, was_created = _upsert(
                store, int(drow[0]), r.district, r.state_ut, r.disease,
                key, key, ev["level"], reason,
                {"forecast_probability": round(p, 4), "threshold": threshold,
                 "model": "hgb_outbreak_prob_v1"},
                key, "forecast", is_test=False,
                actor=caller.get("email", "admin"))
            # Notify ONLY newly created alerts (Dec 2026,
            # alert_notify.py): a repeat check updates the open
            # alert without re-notifying. Before this, forecast
            # alerts were created and returned with NOTHING
            # notified at all. Shared gate: mail to every
            # health-authority user + SMS for Urgent (forecast
            # template — a probability, not a case count).
            notification = None
            if was_created:
                from alert_notify import notify_alert as _notify
                notification = _notify(
                    alert, user_store=_PostgresUserStore(
                        os.environ.get("DATABASE_URL", "")),
                    outbox=_alert_outbox, config=_sending_config)
            created.append({"id": alert["id"], "district": r.district,
                            "disease": r.disease, "level": ev["level"],
                            "probability": round(p, 4), "created": was_created,
                            "notifications": notification})
        return {"as_of_date": key, "threshold": threshold,
                "checked": len(created), "alerts": created,
                "note": ("Forecast alerts are real-data alerts; sending "
                         "stays in test mode unless live SMS/email is configured. "
                         "Newly created alerts are notified (mail to every "
                         "health-authority user, SMS for Urgent); a repeat "
                         "check updates the open alert without re-notifying.")}

    @app.get("/api/v2/risk-map")
    def risk_map(disease: str | None = None, week: str | None = None):
        """District risk for the map-first home screen. Built from the
        cached Stage 2 forecast (call GET /forecast2 first to compute
        it). Grey = no data. Colour is always paired with a label in
        the frontend legend.

        Response shape is the frontend's RiskMapResponse contract:
        ``week`` / ``weeks_available`` / ``generated_at`` / ``disease``
        plus one row per district with the frontend's level words
        (high/watch/low) and ``state`` (the backend's own fields —
        district_id, state_ut, probability, level_label — are kept
        alongside). The risk map is computed for the latest week
        only, so ``weeks_available`` has exactly one entry: the
        as_of week. A ``week`` other than the as_of week is ignored
        (the as_of week is returned, with a note). A ``disease``
        filter returns only that disease's rows.
        """
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        as_of = _ensure_forecast_cache()
        if as_of is None:
            return {"status": "not_computed", "as_of_date": None,
                    "week": None, "weeks_available": [],
                    "generated_at": generated_at,
                    "disease": disease or "",
                    "source": _forecast2.SOURCE_LABEL, "districts": [],
                    "note": "No reports in the database yet — load data first."}
        forecasts = _forecast_cache["forecasts"]
        if disease:
            wanted = disease.strip().lower()
            forecasts = forecasts[forecasts["disease"].str.lower() == wanted]
        best = (forecasts.sort_values("probability", ascending=False)
                .groupby(["state_ut", "district"]).first().reset_index())
        level_map = {"higher": "high", "some": "watch", "lower": "low"}
        districts = []
        for r in best.itertuples():
            p = float(r.probability)
            level = ("higher" if p >= 0.10 else "some" if p >= 0.05
                     else "lower")
            districts.append({
                "district_id": _forecast2.district_id(r.state_ut, r.district),
                "state_ut": r.state_ut, "state": r.state_ut,
                "district": r.district,
                "disease": r.disease, "probability": round(p, 4),
                "level": level_map[level],
                "level_label": {"higher": "Higher risk",
                                "some": "Some risk",
                                "lower": "Lower risk"}[level],
                "cases": None, "baseline": None,
                "reason": (f"Outbreak probability {p:.2f} for {r.disease} "
                           f"in the 2 weeks from {as_of}. Pooled PR-AUC "
                           f"0.048 — low skill: investigate, do not treat "
                           f"as confirmed."),
                "data_date": as_of,
                "as_of_date": as_of,
                "source": _forecast2.SOURCE_LABEL})
        return {"status": "ok", "as_of_date": as_of,
                "week": as_of, "weeks_available": [as_of],
                "generated_at": generated_at,
                "disease": disease or "",
                "source": _forecast2.SOURCE_LABEL, "districts": districts,
                "note": (("Risk is for the latest week only "
                          f"({as_of}); a week other than that is ignored.")
                         if week and week != as_of else _forecast_note())}

    @app.get("/api/v2/beds")
    def beds_v2(state: str | None = None, district: str | None = None,
                include_test: bool = False):
        """Hospital-reported free beds ONLY, with a timestamp, read
        from bed_reports (migration 009) — never an assumed
        hospitalisation percentage presented as fact.

        Live views exclude TEST reports by default: a test report
        (is_test = true) NEVER appears here unless
        ?include_test=true is passed, and test rows are then
        labelled is_test in every row. When no hospital has
        reported for the district the list is honestly empty.

        Response shape is the frontend's BedsV2Response contract
        (``state`` / ``as_of`` / ``source`` / ``hospitals``).
        """
        conn = db.ensure_connected()
        # Latest report per hospital (DISTINCT ON): a hospital that
        # reports twice shows once, with its newest count.
        sql = ("SELECT DISTINCT ON (lower(hospital_name), district_name)"
               " hospital_name, district_name, state_ut, total_beds,"
               " free_beds, icu_free_beds, reported_at, source, is_test,"
               " duplicate_flag FROM bed_reports WHERE 1=1")
        params: list = []
        if not include_test:
            sql += " AND is_test = FALSE"
        if state:
            sql += " AND lower(state_ut) = lower(%s)"
            params.append(state)
        if district:
            sql += " AND lower(district_name) = lower(%s)"
            params.append(district)
        sql += " ORDER BY lower(hospital_name), district_name, reported_at DESC, id DESC"
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        hospitals = [{
            "hospital": r[0], "district": r[1], "state": r[2],
            "total_beds": r[3], "free_beds": r[4], "icu_free_beds": r[5],
            "reported_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
            "source": r[7], "is_test": bool(r[8]),
            "duplicate_flag": bool(r[9]),
        } for r in rows]
        as_of = (max(h["reported_at"][:10] for h in hospitals)
                 if hospitals else db.latest_date())
        return {"state": state or "", "as_of": as_of,
                "source": "hospital-reported free beds",
                "hospitals": hospitals,
                "infrastructure": db.infrastructure(state) if state else None,
                "include_test": include_test,
                "note": ("No hospital has reported free-bed counts yet. "
                         "Beds are shown only from hospital reports with a "
                         "timestamp." if not hospitals else
                         "Free beds are hospital-reported counts with a timestamp — "
                         "not an estimate. TEST rows appear only with ?include_test=true.")}

    @app.get("/api/v2/infrastructure")
    def infrastructure_v2(state: str | None = None):
        """REAL hospital infrastructure (total beds) for a state.

        From hospital_infrastructure (migration 010), transcribed from
        Health Dynamics of India (MoHFW). State-level only — there is
        no district-level bed dataset, so a district is never given a
        bed number here. Returns the newest edition (2024-25) plus the
        2022-23 edition, each with source, source URL and as-on date.
        """
        # No state = All-India total, summed from state rows in code
        # (30 Dec 2026: no All-India row exists in the table, so this
        # returned null on Render; no re-load needed now).
        state = state or "All India"
        infra = db.infrastructure(state)
        if infra is None:
            return {"state": state, "infrastructure": None,
                    "note": ("No verified infrastructure data for this state. "
                             "Run db/load_infrastructure.py after db/migrate.py.")}
        return {"state": state, "infrastructure": infra}

    @app.get("/api/v2/state-dengue")
    def state_dengue_v2():
        """Fresh STATE-WISE dengue (NCVBDC, 2021-2026 provisional).

        State annual cases/deaths only. Never mixed into the district
        weekly series and never fed to the district forecast — see
        state_dengue.py. No database needed; versioned CSV in repo.
        """
        from state_dengue import payload
        return payload()

    @app.post("/api/v2/admin/test-telegram")
    def admin_test_telegram(
            caller: dict = Depends(_auth_require_role("admin"))):
        """Admin-only: send ONE TEST-labelled Telegram message.

        The only bypass of TELEGRAM_TEST_MODE (which stays true in
        Render): an explicit admin click, recipients only from
        TELEGRAM_CHAT_IDS env, rate-limited, outbox-recorded.
        Token/chat ids are never returned. See
        telegram_provider.send_admin_test_telegram.
        """
        from telegram_provider import send_admin_test_telegram
        return send_admin_test_telegram(outbox=_alert_outbox)


