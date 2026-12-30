"""Hospital bed reporting + bed surge alerts (migration 009).

A hospital (or a state/district officer for it) reports free-bed
counts: hospital name, district, total beds, free beds, ICU free
beds (optional), the date/time of the count, and who reported it.
Every row carries its source ("hospital-reported free beds") and
its date — and NO fake hospital data is seeded anywhere: rows only
come from this endpoint, or from a clearly labelled TEST report.

Separate from EpiClim case data. Validation (never silently
fixed): free <= total, free >= 0, total > 0, ICU free <= total,
no future timestamps, district must exist (never guessed — an
unknown district is a 400). A second report from the same
hospital on the same calendar day is FLAGGED for review
(duplicate_flag), never silently overwritten.

is_test: TEST bed reports NEVER appear in live views
(GET /api/v2/beds and GET /api/v2/bed-reports exclude them unless
?include_test=true) and NEVER trigger a real message — the SMS /
email providers refuse to send when is_test is true, and every
alert they raise is labelled TEST.

Alerts (rules in docs/ALERTS.md, thresholds admin-editable in
sending_config — bed_free_pct_threshold, bed_drop_pct):
* free beds < 10% of total -> Urgent (SMS + email)
* free beds down > 50% vs the previous report for the same
  hospital -> Warning (email only); Urgent if the low rule fires too
One open bed alert per hospital + district + day (disease "Beds",
alerts_v2.hospital_name). Lifecycle and 2h Urgent escalation are
the shared alert machinery (alerts_engine.py) — nothing bed-specific.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from alerts_engine import (
    BED_DROP_PCT_DEFAULT,
    BED_FREE_PCT_THRESHOLD_DEFAULT,
    evaluate_bed_trigger,
    upsert_alert,
)
from email_provider import send_alert_email
from sms_provider import (
    InMemoryOutbox,
    SendingConfig,
    bed_template_id_for,
    send_alert_sms,
)
from telegram_provider import (
    send_alert_telegram,
    telegram_configured,
    telegram_recipients_for_alert,
)

BED_SUBMIT_ROLES = ("admin", "state_officer", "district_officer", "clinic_staff")
SOURCE_LABEL = "hospital-reported free beds"


# ---------------------------------------------------------------------------
# Validation (pure — testable with no database)
# ---------------------------------------------------------------------------

def _parse_reported_at(value):
    """Parse an ISO date/datetime (or date) to an aware datetime.
    Returns None when unparseable. A bare date means midnight UTC."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def validate_bed_report_input(data, now=None):
    """Validate one bed report. Returns (cleaned, errors).

    ``cleaned`` has typed values (ints, aware datetime) when there
    are no errors. Nothing here guesses: a bad number, a future
    timestamp, or a missing name is an error, not a correction.
    """
    now = now or datetime.now(timezone.utc)
    errors = []
    data = dict(data or {})

    def _text(key):
        value = data.get(key)
        return str(value).strip() if value is not None else ""

    hospital = _text("hospital_name")
    district = _text("district")
    state = _text("state")
    reported_by = _text("reported_by")
    if not hospital:
        errors.append("hospital_name is required.")
    if not district:
        errors.append("district is required.")
    if not state:
        errors.append("state is required.")
    if not reported_by:
        errors.append("reported_by is required.")

    def _int(key, required=True):
        raw = data.get(key)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            if required:
                errors.append(f"{key} is required.")
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            errors.append(f"{key} must be a whole number, got {raw!r}.")
            return None

    total = _int("total_beds")
    free = _int("free_beds")
    icu_free = _int("icu_free_beds", required=False)
    if total is not None and total <= 0:
        errors.append("total_beds must be more than 0.")
    if free is not None and free < 0:
        errors.append("free_beds cannot be negative.")
    if total is not None and free is not None and free > total:
        errors.append(f"free_beds ({free}) cannot be more than total_beds ({total}).")
    if icu_free is not None and icu_free < 0:
        errors.append("icu_free_beds cannot be negative.")
    if icu_free is not None and total is not None and icu_free > total:
        errors.append(f"icu_free_beds ({icu_free}) cannot be more than total_beds ({total}).")

    reported_at = _parse_reported_at(data.get("reported_at"))
    if reported_at is None:
        if data.get("reported_at") in (None, ""):
            reported_at = now
        else:
            errors.append(f"reported_at is not a valid date/time: {data.get('reported_at')!r}.")
    elif reported_at > now:
        errors.append(f"reported_at {reported_at.isoformat()} is in the future — "
                      "a bed count cannot be reported before it happens.")
    is_test = bool(data.get("is_test", False))
    if errors:
        return {}, errors
    return {
        "hospital_name": hospital,
        "district": district,
        "state": state,
        "total_beds": total,
        "free_beds": free,
        "icu_free_beds": icu_free,
        "reported_at": reported_at,
        "reported_by": reported_by,
        "is_test": is_test,
    }, []


# ---------------------------------------------------------------------------
# Stores — Postgres (real) and in-memory (tests)
# ---------------------------------------------------------------------------

class PostgresBedStore:
    """Postgres bed-report store (psycopg2, DATABASE_URL)."""

    def __init__(self, database_url):
        self.database_url = database_url

    def _conn(self):
        import psycopg2
        return psycopg2.connect(self.database_url)

    def resolve_district(self, state, district):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM districts WHERE lower(state_ut) = lower(%s)"
                " AND lower(district_original) = lower(%s) ORDER BY id LIMIT 1",
                (state, district))
            row = cur.fetchone()
            return row[0] if row else None

    def previous_report(self, hospital_name, district_id, before_dt, is_test):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT free_beds, reported_at FROM bed_reports"
                " WHERE lower(hospital_name) = lower(%s) AND district_id = %s"
                " AND reported_at < %s AND is_test = %s"
                " ORDER BY reported_at DESC LIMIT 1",
                (hospital_name, district_id, before_dt, bool(is_test)))
            row = cur.fetchone()
            return {"free_beds": row[0], "reported_at": row[1]} if row else None

    def has_report_same_day(self, hospital_name, district_id, day, is_test):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT 1 FROM bed_reports WHERE lower(hospital_name) = lower(%s)"
                " AND district_id = %s AND reported_at::date = %s AND is_test = %s"
                " LIMIT 1",
                (hospital_name, district_id, day, bool(is_test)))
            return cur.fetchone() is not None

    def insert_report(self, cleaned, district_id, duplicate_flag):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO bed_reports (hospital_name, district_id, district_name,"
                " state_ut, total_beds, free_beds, icu_free_beds, reported_at,"
                " reported_by, source, is_test, duplicate_flag)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                (cleaned["hospital_name"], district_id, cleaned["district"],
                 cleaned["state"], cleaned["total_beds"], cleaned["free_beds"],
                 cleaned["icu_free_beds"], cleaned["reported_at"],
                 cleaned["reported_by"], SOURCE_LABEL, cleaned["is_test"],
                 duplicate_flag))
            report_id = cur.fetchone()[0]
            conn.commit()
        return self.get_report(report_id)

    def get_report(self, report_id):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM bed_reports WHERE id = %s", (report_id,))
            row = cur.fetchone()
            if row is None:
                return None
            cols = [d.name for d in cur.description]
            return _row_to_report(dict(zip(cols, row)))

    def list_reports(self, state=None, district=None, include_test=False):
        sql = ("SELECT * FROM bed_reports WHERE 1=1")
        params = []
        if not include_test:
            sql += " AND is_test = FALSE"
        if state:
            sql += " AND lower(state_ut) = lower(%s)"
            params.append(state)
        if district:
            sql += " AND lower(district_name) = lower(%s)"
            params.append(district)
        sql += " ORDER BY reported_at DESC, id DESC LIMIT 500"
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            cols = [d.name for d in cur.description]
            return [_row_to_report(dict(zip(cols, r))) for r in cur.fetchall()]

    def list_recipients(self, state, district):
        """Staff who consented to alerts for this state/district.
        Phone numbers are masked by the SMS provider before logging."""
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT name, phone_encrypted, email, consent, opted_out, verified,"
                " telegram_chat_id"
                " FROM alert_recipients WHERE consent = TRUE AND verified = TRUE"
                " AND opted_out = FALSE AND lower(state_ut) = lower(%s)"
                " AND (district_name IS NULL OR lower(district_name) = lower(%s))",
                (state, district))
            return [{"name": r[0], "phone": r[1], "email": r[2],
                     "consent": r[3], "opted_out": r[4], "verified": r[5],
                     "telegram_chat_id": r[6]}
                    for r in cur.fetchall()]

    def get_config(self, key, default):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT value FROM sending_config WHERE key = %s", (key,))
            row = cur.fetchone()
            return row[0] if row else default

    def set_config(self, key, value):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO sending_config (key, value) VALUES (%s, %s)"
                " ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value,"
                " updated_at = now()",
                (key, str(value)))
            conn.commit()


class InMemoryBedStore:
    """In-memory bed store for tests. ``districts`` maps
    (state.lower(), district.lower()) -> district id."""

    def __init__(self, districts=None):
        self.districts = districts or {}
        self.reports = []
        self.config = {"bed_free_pct_threshold": "10", "bed_drop_pct": "50",
                       "paused": "false"}
        self.recipients = []
        self._next_id = 1

    def resolve_district(self, state, district):
        return self.districts.get((state.strip().lower(), district.strip().lower()))

    def previous_report(self, hospital_name, district_id, before_dt, is_test):
        cands = [r for r in self.reports
                 if r["hospital_name"].lower() == hospital_name.lower()
                 and r["district_id"] == district_id
                 and r["reported_at"] < before_dt
                 and r["is_test"] == bool(is_test)]
        if not cands:
            return None
        prev = max(cands, key=lambda r: r["reported_at"])
        return {"free_beds": prev["free_beds"], "reported_at": prev["reported_at"]}

    def has_report_same_day(self, hospital_name, district_id, day, is_test):
        return any(r["hospital_name"].lower() == hospital_name.lower()
                   and r["district_id"] == district_id
                   and str(r["reported_at"])[:10] == str(day)[:10]
                   and r["is_test"] == bool(is_test)
                   for r in self.reports)

    def insert_report(self, cleaned, district_id, duplicate_flag):
        row = {"id": self._next_id, "district_id": district_id,
               "district_name": cleaned["district"], "state_ut": cleaned["state"],
               "total_beds": cleaned["total_beds"], "free_beds": cleaned["free_beds"],
               "icu_free_beds": cleaned["icu_free_beds"],
               "reported_at": cleaned["reported_at"],
               "reported_by": cleaned["reported_by"], "source": SOURCE_LABEL,
               "is_test": cleaned["is_test"], "duplicate_flag": duplicate_flag,
               "review_note": None, "hospital_name": cleaned["hospital_name"]}
        self._next_id += 1
        self.reports.append(row)
        return dict(row)

    def get_report(self, report_id):
        for r in self.reports:
            if r["id"] == report_id:
                return dict(r)
        return None

    def list_reports(self, state=None, district=None, include_test=False):
        out = [dict(r) for r in self.reports]
        if not include_test:
            out = [r for r in out if not r["is_test"]]
        if state:
            out = [r for r in out if r["state_ut"].lower() == state.lower()]
        if district:
            out = [r for r in out if r["district_name"].lower() == district.lower()]
        out.sort(key=lambda r: (str(r["reported_at"]), r["id"]), reverse=True)
        return out

    def list_recipients(self, state, district):
        return [dict(r) for r in self.recipients
                if r.get("consent") and r.get("verified") and not r.get("opted_out")
                and r.get("state_ut", "").lower() == state.lower()
                and (not r.get("district_name")
                     or r["district_name"].lower() == district.lower())]

    def get_config(self, key, default):
        return self.config.get(key, default)

    def set_config(self, key, value):
        self.config[key] = str(value)


def _row_to_report(d):
    for key in ("reported_at", "created_at"):
        value = d.get(key)
        if value is not None and not isinstance(value, str):
            d[key] = value.isoformat() if hasattr(value, "isoformat") else str(value)
    return d


def _float_config(store, key, default):
    try:
        return float(store.get_config(key, str(default)))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

class BedReportIn(BaseModel):
    hospital_name: str = ""
    district: str = ""
    state: str = ""
    total_beds: Optional[int] = None
    free_beds: Optional[int] = None
    icu_free_beds: Optional[int] = None
    reported_at: Optional[str] = None
    reported_by: str = ""
    is_test: bool = False


class BedReportOut(BaseModel):
    id: int
    hospital_name: str
    district_id: Optional[int] = None
    district_name: str
    state_ut: str
    total_beds: int
    free_beds: int
    icu_free_beds: Optional[int] = None
    reported_at: str
    reported_by: str
    source: str = SOURCE_LABEL
    is_test: bool = False
    duplicate_flag: bool = False


class AlertOut(BaseModel):
    id: int
    district_id: Optional[int] = None
    district_name: str
    state_ut: str
    disease: str
    period_start: str
    period_end: str
    level: str
    status: str
    plain_reason: str
    counts_json: dict = Field(default_factory=dict)
    data_dates: Optional[str] = None
    source: str
    is_test: bool
    hospital_name: Optional[str] = None
    created_at: str


class BedSettingsIn(BaseModel):
    bed_free_pct_threshold: Optional[float] = None
    bed_drop_pct: Optional[float] = None
    paused: Optional[bool] = None


def _serialise_alert(alert):
    a = dict(alert)
    for key in ("period_start", "period_end", "created_at",
                "acknowledged_at", "closed_at"):
        value = a.get(key)
        if value is not None and not isinstance(value, str):
            a[key] = value.isoformat() if hasattr(value, "isoformat") else str(value)
    a.setdefault("hospital_name", None)
    return AlertOut(**{k: a.get(k) for k in AlertOut.model_fields})


def _check_submit_scope(caller, state, district):
    role = caller.get("role")
    if role not in BED_SUBMIT_ROLES:
        raise HTTPException(status_code=403,
                            detail="Bed reports are for hospital, district, state and admin users.")
    if caller.get("state") and caller["state"].lower() != state.lower():
        raise HTTPException(status_code=403, detail="Report is outside your state scope.")
    if caller.get("district") and caller["district"].lower() != district.lower():
        raise HTTPException(status_code=403, detail="Report is outside your district scope.")


def create_bed_reports_router(store, alert_store=None, outbox=None,
                              config=None, caller_dep=None,
                              health_authority_emails=None):
    """Router factory. ``caller_dep`` MUST be the real JWT caller
    (main.py passes its _v2_caller); tests pass a fake that returns
    an admin caller dict. Never wire this router with no caller.

    ``health_authority_emails`` is an optional zero-arg callable
    returning the alert-email addresses of every health-authority
    user (main.py passes one that reads the users table). Bed
    alerts email those addresses too — every health-authority
    user, not just the staff in the alert_recipients table for
    this district. A broken callable never stops the alert: it
    is caught and the district recipients are still emailed."""
    if caller_dep is None:
        raise ValueError("create_bed_reports_router needs a caller_dep (real JWT auth).")
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig.from_env()
    router = APIRouter(prefix="/api/v2", tags=["bed-reports"])

    @router.post("/bed-reports", status_code=201)
    def submit_bed_report(body: BedReportIn, caller: dict = Depends(caller_dep)):
        cleaned, errors = validate_bed_report_input(body.model_dump())
        if errors:
            raise HTTPException(status_code=422, detail="; ".join(errors))
        _check_submit_scope(caller, cleaned["state"], cleaned["district"])
        district_id = store.resolve_district(cleaned["state"], cleaned["district"])
        if district_id is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown district {cleaned['district']!r} in {cleaned['state']!r} — "
                       "check the spelling. Districts are never guessed.")
        prev = store.previous_report(cleaned["hospital_name"], district_id,
                                     cleaned["reported_at"], cleaned["is_test"])
        duplicate = store.has_report_same_day(
            cleaned["hospital_name"], district_id,
            str(cleaned["reported_at"])[:10], cleaned["is_test"])
        report = store.insert_report(cleaned, district_id, duplicate)
        alert = None
        notifications = {"sms": 0, "telegram": 0, "email": 0,
                         "note": "No alert fired."}
        if alert_store is not None:
            pct_threshold = _float_config(store, "bed_free_pct_threshold",
                                          BED_FREE_PCT_THRESHOLD_DEFAULT)
            drop_threshold = _float_config(store, "bed_drop_pct",
                                           BED_DROP_PCT_DEFAULT)
            trigger = evaluate_bed_trigger(
                cleaned["total_beds"], cleaned["free_beds"],
                prev_free_beds=prev["free_beds"] if prev else None,
                prev_reported_at=prev["reported_at"] if prev else None,
                hospital_name=cleaned["hospital_name"],
                district_name=cleaned["district"], state_ut=cleaned["state"],
                reported_at=cleaned["reported_at"],
                free_pct_threshold=pct_threshold, drop_pct=drop_threshold)
            if trigger["level"] is not None:
                if cleaned["is_test"]:
                    reason = "TEST: " + trigger["reason"] + " TEST data only."
                else:
                    reason = trigger["reason"]
                day = str(cleaned["reported_at"])[:10]
                alert, _created = upsert_alert(
                    alert_store, district_id, cleaned["district"],
                    cleaned["state"], "Beds", day, day, trigger["level"],
                    reason, trigger["counts"], day, "bed_report",
                    is_test=cleaned["is_test"],
                    actor=caller.get("username", "anonymous"),
                    hospital_name=cleaned["hospital_name"])
                notifications = _notify_bed_alert(
                    store, alert, outbox, config)
        return {"report": BedReportOut(**{k: _row_to_report(dict(report)).get(k)
                                          for k in BedReportOut.model_fields}),
                "alert": _serialise_alert(alert) if alert else None,
                "notifications": notifications}

    def _notify_bed_alert(store, alert, outbox, config):
        """Telegram (Urgent only, free, default) + email (Warning
        and Urgent) for a bed alert, via the shared outbox. When
        no Telegram bot is configured, SMS (paid fallback) is
        used for Urgent instead. Test mode logs only — a TEST
        alert can never send a real message. Returns counts
        (sms / telegram / email).

        Email goes to TWO groups, deduped: the consented staff in
        the alert_recipients table for this state/district, AND
        every health-authority user (via health_authority_emails)
        — so a bed alert reaches all health-authority users even
        when no district recipient is configured. The phone
        message still goes only to the consented, verified
        recipients (phone contact needs consent)."""
        paused = config.paused or str(store.get_config("paused", "false")).lower() == "true"
        if paused:
            return {"sms": 0, "telegram": 0, "email": 0,
                    "note": "Sending paused by admin — nothing sent or logged."}
        recipients = store.list_recipients(alert["state_ut"], alert["district_name"])
        ha_emails: list[str] = []
        if health_authority_emails is not None:
            try:
                ha_emails = [e for e in (health_authority_emails() or [])
                             if e and "@" in str(e)]
            except Exception:
                # A broken users lookup must never stop the alert.
                ha_emails = []
        emails: list[str] = []
        _seen: set[str] = set()
        for addr in [r["email"] for r in recipients if r.get("email")] + ha_emails:
            key = str(addr).strip().lower()
            if key and "@" in key and key not in _seen:
                _seen.add(key)
                emails.append(key)
        if not recipients and not emails and not (
                telegram_configured()
                and telegram_recipients_for_alert(alert, store)):
            return {"sms": 0, "telegram": 0, "email": 0,
                    "note": "No alert recipients configured for this state/district — "
                            "see docs/NEEDS_FROM_ME.md. Nothing sent."}
        sms_records = []
        telegram_records = []
        if alert["level"] == "Urgent":
            if telegram_configured():
                telegram_records = send_alert_telegram(
                    alert,
                    telegram_recipients_for_alert(alert, store),
                    bed_template_id_for("Urgent"),
                    outbox=outbox, config=config)
            else:
                sms_records = send_alert_sms(
                    alert, recipients, bed_template_id_for("Urgent"),
                    outbox=outbox, config=config)
        email_records = send_alert_email(alert, emails, outbox=outbox) if emails else []
        return {"sms": len(sms_records), "telegram": len(telegram_records),
                "email": len(email_records),
                "note": ("TEST MODE — logged only, nothing sent."
                         if alert.get("is_test") else
                         "Logged to the outbox (test mode unless live sending is configured).")}

    @router.get("/bed-reports")
    def list_bed_reports(state: Optional[str] = None,
                         district: Optional[str] = None,
                         include_test: bool = Query(default=False),
                         caller: dict = Depends(caller_dep)):
        reports = store.list_reports(state, district, include_test=include_test)
        from alerts_engine import apply_role_scope
        reports = apply_role_scope(reports, caller.get("role"),
                                   district=caller.get("district"),
                                   state=caller.get("state"))
        return {"count": len(reports), "include_test": include_test,
                "source": SOURCE_LABEL,
                "note": ("TEST reports are excluded unless ?include_test=true; "
                         "they never appear in live views."),
                "reports": [_row_to_report(r) for r in reports]}

    @router.get("/bed-settings")
    def get_bed_settings(caller: dict = Depends(caller_dep)):
        return {
            "bed_free_pct_threshold": _float_config(
                store, "bed_free_pct_threshold", BED_FREE_PCT_THRESHOLD_DEFAULT),
            "bed_drop_pct": _float_config(store, "bed_drop_pct", BED_DROP_PCT_DEFAULT),
            "paused": str(store.get_config("paused", "false")).lower() == "true",
            "note": ("Admin-editable defaults, not measured science. "
                     "Low-beds rule: free beds below this % of total -> Urgent. "
                     "Drop rule: free beds down by more than this % vs the "
                     "previous report for the same hospital -> Warning."),
        }

    @router.put("/bed-settings")
    def update_bed_settings(body: BedSettingsIn, caller: dict = Depends(caller_dep)):
        if caller.get("role") != "admin":
            raise HTTPException(status_code=403, detail="Admin only.")
        if body.bed_free_pct_threshold is not None:
            if not 0 < body.bed_free_pct_threshold <= 100:
                raise HTTPException(status_code=400,
                                    detail="bed_free_pct_threshold must be between 0 and 100.")
            store.set_config("bed_free_pct_threshold", body.bed_free_pct_threshold)
        if body.bed_drop_pct is not None:
            if not 0 < body.bed_drop_pct <= 100:
                raise HTTPException(status_code=400,
                                    detail="bed_drop_pct must be between 0 and 100.")
            store.set_config("bed_drop_pct", body.bed_drop_pct)
        if body.paused is not None:
            store.set_config("paused", "true" if body.paused else "false")
        return get_bed_settings(caller)

    return router
