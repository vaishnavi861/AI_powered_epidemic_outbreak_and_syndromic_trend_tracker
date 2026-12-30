"""Day 4 — shapes of the answers the APIs send back.

Plain words: these are just the labels on each reply, so the
dashboard (Day 5) knows what to expect. No numbers live here —
the numbers come from database.py and forecasting.py.
"""

from typing import List, Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    project: str
    status: str
    database_mode: str  # "postgres" — the only mode
    prophet_installed: bool
    note: str


class ForecastWeek(BaseModel):
    date: str  # Monday of the week being predicted, YYYY-MM-DD
    predicted_cases: float  # Prophet yhat, rounded to 1 decimal
    lower_cases: float  # low end of the forecast range (yhat_lower)
    upper_cases: float  # high end of the forecast range (yhat_upper)
    actual_cases: Optional[float] = None  # real cases, if that week is in our data


class ForecastResponse(BaseModel):
    state: str
    district: Optional[str] = None
    disease: str
    model: str  # always "prophet" — it is the main forecaster
    trained_on: str  # which weeks Prophet was trained on
    forecast_weeks: List[ForecastWeek]
    backtest: dict  # the real Day 1 / Day 2 test scores for this combo, if known
    note: str


class TrendWeek(BaseModel):
    date: str
    cases: int


class TrendResponse(BaseModel):
    state: str
    district: Optional[str] = None
    disease: str
    weeks_returned: int
    weeks_available: int
    total_cases: int
    weeks: List[TrendWeek]


class StateTotal(BaseModel):
    """One state in GET /states: real totals from the database."""
    state: str
    rows: int  # raw district-week reports in the file (not filled weeks)
    total_cases: int
    districts: int
    first_week: str
    last_week: str
    can_forecast: bool  # rows >= MIN_ROWS_TO_FORECAST (see main.py)


class DistrictTotal(BaseModel):
    """One district in GET /districts, ranked by total cases."""
    district: str
    rows: int
    total_cases: int


class NipahCluster(BaseModel):
    """One flagged AES cluster in GET /nipah/clusters (Day 6 rule)."""
    district: str
    state: str
    week: str  # Monday of the flagged week, YYYY-MM-DD
    cases: int  # AES cases that week
    baseline_8w: float  # mean AES cases in the previous 8 weeks
    reason: str  # "Spike above recent average" or "New appearance …"


class BedsResponse(BaseModel):
    state: str
    district: Optional[str] = None
    disease: str
    total_beds: int
    bed_source: str
    forecast_cases_next_4_weeks: Optional[float] = None
    hospitalisation_rate_assumption: float  # 0.10 = 10%, an assumption, not measured
    beds_needed: Optional[float] = None
    beds_free_after_need: Optional[int] = None
    # District beds are NEVER measured — only estimated from the
    # state total when the caller supplies a facility share.
    district_facility_share: Optional[float] = None
    district_beds_estimate: Optional[int] = None
    district_beds_basis: Optional[str] = None
    note: str


class IngestRejectedRow(BaseModel):
    row: int  # 1-based data-row number (header excluded)
    reason: str


class IngestResponse(BaseModel):
    rows_added: int
    rows_rejected: List[IngestRejectedRow]
    new_latest_date: Optional[str] = None  # newest week in the store now
    states: List[str]
    districts: List[str]
    database_mode: str  # "postgres" — the only mode
    stored_in: str  # where the rows went (table, or file path)
    note: str


class AlertItem(BaseModel):
    id: int
    state: str
    district: Optional[str] = None
    disease: str
    alert_date: str
    forecast_cases: float
    threshold: float
    message: str
    reason: Optional[str] = None  # plain-language reason, e.g. what drove it
    created_at: str


class XGBoostCheckResponse(BaseModel):
    state: str
    disease: str
    observed_surge: dict  # latest real week vs 2x the prior-4-week average
    xgboost: dict  # Day 2 model prediction for the latest week + SHAP top-3
    alert_raised: bool
    reason: str  # one plain-language reason string for the alert
    note: str


class AlertCheckResponse(BaseModel):
    state: str
    disease: str
    rule: str
    recent_4_week_average: float
    threshold: float
    forecast_next_4_weeks: List[ForecastWeek]
    alert_raised: bool
    alert: Optional[AlertItem] = None
    # XGBoost second opinion on the latest real week (observed surge
    # + SHAP reasons). Present whenever it could be computed.
    xgboost_check: Optional[XGBoostCheckResponse] = None
    # Delivery status per channel (dashboard / email / SMS) —
    # built by alert_notify.legacy_delivery_status from the
    # shared mail + SMS gate (Dec 2026): email to every
    # health-authority user, SMS for Urgent. Test mode logs only.
    delivery_status: Optional[dict] = None
    note: str


class ModelRun(BaseModel):
    model: str
    test_year: int
    mae: float
    rmse: float
    notes: str
