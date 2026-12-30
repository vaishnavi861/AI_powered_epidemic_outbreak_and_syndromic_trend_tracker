"""Stage 3 — Clinic (syndromic) reports.

FastAPI router for reports filed by health facilities (PHC / CHC /
hospital). This stream is SEPARATE from the IDSP/epiclim data: it
is syndromic counts filed by a facility, including zero reports,
and it is NEVER written into ``disease_reports`` or fed to the
forecast. See docs/CLINIC-REPORTS.md for the full contract and the
offline-queue spec.

Wiring (coordinator — this module does NOT touch main.py)::

    from clinic import PostgresClinicStore, make_clinic_router
    from sse import bus
    clinic_store = PostgresClinicStore(os.environ["DATABASE_URL"])
    app.include_router(make_clinic_router(clinic_store, publish=bus.publish))

Auth placeholder
----------------
There is no real auth in this module yet. ``require_clinic_caller``
reads ``X-Facility-Id`` (must match the facility_id in the body)
and ``X-Caller-Role``. The coordinator MUST replace it with the
real check from auth.py (``require_permission``) before this is
exposed beyond a trusted network — see the TODO in the function.
Until then, any caller that supplies a facility_id can file for
that facility.

Rules (all enforced here, in both stores)
-----------------------------------------
* Exactly-once sync: ``client_uuid`` is UNIQUE. A second submit
  with the same ``client_uuid`` returns the ORIGINAL row (HTTP 200,
  ``"duplicate": true``) and never creates a second row — even if
  the numbers differ.
* Duplicate detection: same facility + disease + report_date with a
  DIFFERENT client_uuid is stored but flagged
  (``duplicate_flag='same-key'``, ``review_status='review'``).
* Implausible jump: cases > 1000, or cases > 10x the facility's
  recent median (last 8 weeks, same disease, non-zero reports) is
  flagged (``implausible_flag``, ``review_status='review'``) but
  STILL STORED — flagging never drops data.
* Zero reports (cases = 0) are accepted; ``is_zero_report`` is set.
* deaths > cases is rejected (HTTP 422) — it is a data-entry error,
  not a judgement call. Negative numbers are rejected the same way.
"""

from __future__ import annotations

import statistics
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Callable

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from alert_notify import notify_alert
from alerts_engine import evaluate_clinic_trigger, upsert_alert

IMPLAUSIBLE_ABSOLUTE = 1000   # cases in one day from one facility
IMPLAUSIBLE_MULTIPLE = 10.0   # x the facility's recent median
RECENT_WEEKS = 8              # look-back window for the median


# ------------------------------------------------------------------
# API models
# ------------------------------------------------------------------
class ClinicReportIn(BaseModel):
    facility_id: int
    reported_by: str | None = None
    report_date: date
    disease: str = Field(min_length=1)
    cases: int = Field(ge=0)
    deaths: int = Field(ge=0)
    is_test: bool = False
    client_uuid: uuid.UUID


class ClinicReportFormIn(BaseModel):
    """The shape the Report screen actually sends (Dec 2026 fix).

    The old frontend posted {reporter_name, facility, district,
    state, disease, week, cases, deaths, notes} to
    POST /clinic/reports, which requires facility_id / report_date
    / client_uuid — so every submit failed 422 and the report was
    silently queued instead of filed. This form model accepts the
    human fields; the endpoint resolves (or registers) the facility
    by name + district, generates the exactly-once client_uuid
    server-side, and files the report through the same
    submit_report() rules. ``is_test`` defaults to True: a report
    filed from the demo form is TEST unless the filer explicitly
    unticks it, so demo data can never leak into live views.
    """
    reporter_name: str = Field(min_length=1)
    facility: str = Field(min_length=1)
    district: str = Field(min_length=1)
    state: str = Field(min_length=1)
    disease: str = Field(min_length=1)
    week: date
    cases: int = Field(ge=0)
    deaths: int = Field(ge=0)
    notes: str | None = None
    is_test: bool = True


class ClinicReportOut(BaseModel):
    id: int
    facility_id: int
    reported_by: str | None
    report_date: date
    disease: str
    cases: int
    deaths: int
    is_zero_report: bool
    is_test: bool
    duplicate_flag: str
    implausible_flag: bool
    implausible_reason: str | None = None
    review_status: str
    review_reason: str | None = None
    client_uuid: uuid.UUID
    duplicate: bool = False  # True when this response is a replay of an earlier submit


# ------------------------------------------------------------------
# Stores — same rules, two backends. The router only talks to the
# store interface, so tests run against the memory store and
# production runs against Postgres (migration 005 tables).
# ------------------------------------------------------------------
@dataclass
class ClinicRecord:
    id: int
    facility_id: int
    reported_by: str | None
    report_date: date
    disease: str
    cases: int
    deaths: int
    is_zero_report: bool
    is_test: bool
    duplicate_flag: str = "none"
    implausible_flag: bool = False
    implausible_reason: str | None = None
    review_status: str = "ok"
    review_reason: str | None = None
    client_uuid: uuid.UUID = field(default_factory=uuid.uuid4)


def flag_report(record: ClinicRecord,
                same_key_exists: bool,
                recent_cases: list[int]) -> ClinicRecord:
    """Apply the duplicate / implausible rules to a new report.
    Pure function — shared by both stores and unit-tested directly."""
    reasons = []
    if same_key_exists:
        record.duplicate_flag = "same-key"
        reasons.append("same facility + disease + date already reported")
    recent_nonzero = [c for c in recent_cases if c > 0]
    if record.cases > IMPLAUSIBLE_ABSOLUTE:
        record.implausible_flag = True
        record.implausible_reason = (
            f"cases ({record.cases}) above absolute limit {IMPLAUSIBLE_ABSOLUTE}")
    elif recent_nonzero:
        median = statistics.median(recent_nonzero)
        if median > 0 and record.cases > IMPLAUSIBLE_MULTIPLE * median:
            record.implausible_flag = True
            record.implausible_reason = (
                f"cases ({record.cases}) > 10x recent median ({median:g}) "
                f"for this facility + disease")
    if record.implausible_flag:
        reasons.append(record.implausible_reason or "implausible jump")
    if reasons:
        record.review_status = "review"
        record.review_reason = "; ".join(reasons)
    return record


class MemoryClinicStore:
    """In-memory store for tests and local demos. Same rules as Postgres."""

    def __init__(self):
        self._by_uuid: dict[uuid.UUID, ClinicRecord] = {}
        self._rows: list[ClinicRecord] = []
        self._next_id = 1

    def get_by_uuid(self, client_uuid: uuid.UUID) -> ClinicRecord | None:
        return self._by_uuid.get(client_uuid)

    def recent_cases(self, facility_id: int, disease: str,
                     before: date, weeks: int = RECENT_WEEKS) -> list[int]:
        from datetime import timedelta
        start = before - timedelta(weeks=weeks)
        return [r.cases for r in self._rows
                if r.facility_id == facility_id and r.disease == disease
                and start <= r.report_date < before]

    def same_key_exists(self, facility_id: int, disease: str,
                        report_date: date) -> bool:
        return any(r.facility_id == facility_id and r.disease == disease
                   and r.report_date == report_date for r in self._rows)

    def insert(self, record: ClinicRecord) -> ClinicRecord:
        record.id = self._next_id
        self._next_id += 1
        self._rows.append(record)
        self._by_uuid[record.client_uuid] = record
        return record

    def list(self, facility_id: int | None = None, disease: str | None = None,
             review_status: str | None = None) -> list[ClinicRecord]:
        rows = self._rows
        if facility_id is not None:
            rows = [r for r in rows if r.facility_id == facility_id]
        if disease:
            rows = [r for r in rows if r.disease.lower() == disease.lower()]
        if review_status:
            rows = [r for r in rows if r.review_status == review_status]
        return sorted(rows, key=lambda r: (r.report_date, r.id), reverse=True)

    def get(self, report_id: int) -> ClinicRecord | None:
        return next((r for r in self._rows if r.id == report_id), None)


class PostgresClinicStore:
    """Postgres store (migration 005 ``clinic_reports`` table).
    psycopg2 is imported lazily so ``import clinic`` works without it."""

    def __init__(self, database_url: str):
        self.database_url = database_url

    def _conn(self):
        import psycopg2
        return psycopg2.connect(self.database_url)

    def get_by_uuid(self, client_uuid: uuid.UUID) -> ClinicRecord | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM clinic_reports WHERE client_uuid = %s",
                        (str(client_uuid),))
            row = cur.fetchone()
            return _row_to_record(cur, row) if row else None

    def recent_cases(self, facility_id: int, disease: str,
                     before: date, weeks: int = RECENT_WEEKS) -> list[int]:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT cases FROM clinic_reports
                   WHERE facility_id = %s AND disease = %s
                     AND report_date >= %s::date - (%s || ' weeks')::interval
                     AND report_date < %s::date AND is_test = FALSE""",
                (facility_id, disease, before, weeks, before))
            return [r[0] for r in cur.fetchall()]

    def same_key_exists(self, facility_id: int, disease: str,
                        report_date: date) -> bool:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT 1 FROM clinic_reports
                   WHERE facility_id = %s AND disease = %s
                     AND report_date = %s LIMIT 1""",
                (facility_id, disease, report_date))
            return cur.fetchone() is not None

    def insert(self, record: ClinicRecord) -> ClinicRecord:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                """INSERT INTO clinic_reports
                   (facility_id, reported_by, report_date, disease, cases,
                    deaths, is_zero_report, is_test, duplicate_flag,
                    implausible_flag, implausible_reason, review_status,
                    review_reason, client_uuid)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id""",
                (record.facility_id, record.reported_by, record.report_date,
                 record.disease, record.cases, record.deaths,
                 record.is_zero_report, record.is_test,
                 record.duplicate_flag, record.implausible_flag,
                 record.implausible_reason, record.review_status,
                 record.review_reason, str(record.client_uuid)))
            record.id = cur.fetchone()[0]
        conn.commit()
        return record

    def list(self, facility_id: int | None = None, disease: str | None = None,
             review_status: str | None = None) -> list[ClinicRecord]:
        with self._conn() as conn, conn.cursor() as cur:
            q = "SELECT * FROM clinic_reports WHERE 1=1"
            params: list = []
            if facility_id is not None:
                q += " AND facility_id = %s"
                params.append(facility_id)
            if disease:
                q += " AND lower(disease) = lower(%s)"
                params.append(disease)
            if review_status:
                q += " AND review_status = %s"
                params.append(review_status)
            q += " ORDER BY report_date DESC, id DESC"
            cur.execute(q, params)
            return [_row_to_record(cur, r) for r in cur.fetchall()]

    def get(self, report_id: int) -> ClinicRecord | None:
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM clinic_reports WHERE id = %s", (report_id,))
            row = cur.fetchone()
            return _row_to_record(cur, row) if row else None


def _row_to_record(cur, row) -> ClinicRecord:
    cols = [d.name for d in cur.description]
    d = dict(zip(cols, row))
    return ClinicRecord(
        id=d["id"], facility_id=d["facility_id"],
        reported_by=d.get("reported_by"), report_date=d["report_date"],
        disease=d["disease"], cases=d["cases"], deaths=d["deaths"],
        is_zero_report=d["is_zero_report"], is_test=d["is_test"],
        duplicate_flag=d["duplicate_flag"],
        implausible_flag=d["implausible_flag"],
        implausible_reason=d.get("implausible_reason"),
        review_status=d["review_status"],
        review_reason=d.get("review_reason"),
        client_uuid=uuid.UUID(str(d["client_uuid"])))


# ------------------------------------------------------------------
# Auth placeholder — coordinator MUST replace with real auth.
# ------------------------------------------------------------------
def require_clinic_caller(
        x_facility_id: int | None = Header(default=None),
        x_caller_role: str | None = Header(default=None)):
    """TODO (coordinator): replace with auth.py ``require_permission``.

    Until then: if the caller sends ``X-Facility-Id`` it must match
    the facility_id in the request body (checked in the endpoint);
    ``X-Caller-Role`` is recorded for the audit trail only. This
    header check is NOT real authentication — it only stops an
    obvious cross-facility mix-up. Do not expose this router on a
    public network with this placeholder in place.
    """
    return {"facility_id": x_facility_id, "role": x_caller_role}


def _to_out(record: ClinicRecord, duplicate: bool = False) -> ClinicReportOut:
    return ClinicReportOut(
        id=record.id, facility_id=record.facility_id,
        reported_by=record.reported_by, report_date=record.report_date,
        disease=record.disease, cases=record.cases, deaths=record.deaths,
        is_zero_report=record.is_zero_report, is_test=record.is_test,
        duplicate_flag=record.duplicate_flag,
        implausible_flag=record.implausible_flag,
        implausible_reason=record.implausible_reason,
        review_status=record.review_status,
        review_reason=record.review_reason,
        client_uuid=record.client_uuid, duplicate=duplicate)


def submit_report(store, data: ClinicReportIn,
                  publish: Callable[[str, dict], None] | None = None
                  ) -> tuple[ClinicReportOut, int]:
    """Shared submit logic (used by the endpoint and the tests)."""
    if data.deaths > data.cases:
        raise HTTPException(status_code=422,
                            detail="deaths cannot exceed cases")
    existing = store.get_by_uuid(data.client_uuid)
    if existing is not None:
        # Exactly-once: replay the original, never a second row.
        return _to_out(existing, duplicate=True), 200
    record = ClinicRecord(
        id=0, facility_id=data.facility_id, reported_by=data.reported_by,
        report_date=data.report_date, disease=data.disease,
        cases=data.cases, deaths=data.deaths,
        is_zero_report=(data.cases == 0), is_test=data.is_test,
        client_uuid=data.client_uuid)
    flag_report(record,
                same_key_exists=store.same_key_exists(
                    data.facility_id, data.disease, data.report_date),
                recent_cases=store.recent_cases(
                    data.facility_id, data.disease, data.report_date))
    record = store.insert(record)
    if publish is not None:
        publish("clinic.report", {
            "id": record.id, "facility_id": record.facility_id,
            "disease": record.disease, "cases": record.cases,
            "deaths": record.deaths, "report_date": str(record.report_date),
            "review_status": record.review_status,
            "implausible_flag": record.implausible_flag})
    return _to_out(record), 201


def _resolve_facility_id(db_url, facility_name, district, state):
    """Resolve a facility name to a facilities.id, registering it
    when unknown. Returns the id, or 1 when no database is wired
    (in-memory store / tests — the id is only a grouping key there).

    The district is looked up case-insensitively and stored when
    known; a district that does not match is stored as NULL, never
    guessed. A facility is matched on name + state so two states
    can each have a PHC with the same name.
    """
    if not db_url:
        return 1
    import psycopg2
    conn = psycopg2.connect(db_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM districts WHERE lower(state_ut)=lower(%s)"
                " AND lower(district_original)=lower(%s)",
                (state, district))
            row = cur.fetchone()
            district_id = row[0] if row else None
            cur.execute(
                "SELECT id FROM facilities WHERE lower(name)=lower(%s)"
                " AND lower(state_ut)=lower(%s) ORDER BY id LIMIT 1",
                (facility_name, state))
            row = cur.fetchone()
            if row:
                return row[0]
            cur.execute(
                "INSERT INTO facilities (name, facility_type, district_id,"
                " state_ut) VALUES (%s, 'Other', %s, %s) RETURNING id",
                (facility_name, district_id, state))
            facility_id = cur.fetchone()[0]
        conn.commit()
        return facility_id
    finally:
        conn.close()


def _district_id(db_url, state, district):
    """districts.id for a state + district, or None (no DB wired
    / unknown district — districts are never guessed)."""
    if not db_url:
        return None
    import psycopg2
    conn = psycopg2.connect(db_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM districts WHERE lower(state_ut)=lower(%s)"
                " AND lower(district_original)=lower(%s)",
                (state, district))
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()


def _facility_location(db_url, facility_id):
    """(district, state) for a facility id, or (None, None)."""
    if not db_url:
        return None, None
    import psycopg2
    conn = psycopg2.connect(db_url)
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT d.district_original, f.state_ut FROM facilities f"
                " LEFT JOIN districts d ON f.district_id = d.id"
                " WHERE f.id = %s", (facility_id,))
            row = cur.fetchone()
            return (row[0], row[1]) if row else (None, None)
    finally:
        conn.close()


def make_clinic_router(store, publish: Callable[[str, dict], None] | None = None,
                       db_url: str | None = None, alert_store=None,
                       outbox=None, config=None, user_store=None,
                       sms_store=None
                       ) -> APIRouter:
    """Router for ``/clinic/...``. NOT wired into main.py — the
    coordinator wires it (see module docstring).

    Alert wiring (Dec 2026, alert_notify.py): when
    ``alert_store`` is given, a newly filed report is checked
    against the clinic trigger (alerts_engine:
    evaluate_clinic_trigger, cases vs the prior-28-day daily
    mean) and, if it fires, ONE open alert is upserted and
    notified — mail to every health-authority user + SMS for
    Urgent, via the shared notify_alert() gate. A replayed
    submit (same client_uuid, exactly-once) never re-alerts.
    With no alert_store the router only files reports, as
    before — the tests that wire no alert store are unaffected.
    """
    router = APIRouter()

    def _raise_clinic_alert(record, district, state):
        """Evaluate + upsert + notify for one filed report.
        Returns (alert_dict-or-None, notification-or-None)."""
        if alert_store is None or not district or not state:
            return None, None
        history = store.recent_cases(record.facility_id, record.disease,
                                     record.report_date, weeks=4)
        ev = evaluate_clinic_trigger(record.cases, history)
        if ev["level"] is None:
            return None, None
        period = str(record.report_date)
        reason = (("TEST: " if record.is_test else "")
                  + ev["reason"])
        district_id = _district_id(db_url, state, district) or 1
        alert, created = upsert_alert(
            alert_store, district_id, district, state, record.disease,
            period, period, ev["level"], reason, ev["counts"],
            period, "clinic", is_test=record.is_test,
            actor=record.reported_by or "clinic")
        notification = None
        if created:
            notification = notify_alert(
                alert, user_store=user_store, sms_store=sms_store,
                outbox=outbox, config=config)
        return alert, notification

    @router.post("/clinic/reports")
    def post_report(data: ClinicReportIn,
                    caller: dict = Depends(require_clinic_caller)):
        if (caller["facility_id"] is not None
                and caller["facility_id"] != data.facility_id):
            raise HTTPException(
                status_code=403,
                detail="X-Facility-Id does not match facility_id in the body")
        out, status = submit_report(store, data, publish=publish)
        # 201 on first submit, 200 when replaying an earlier submit
        # (same client_uuid) — the decorator must not fix the code.
        body = jsonable_encoder(out)
        alert = notification = None
        if status == 201:
            record = store.get(out.id)
            if record is not None:
                district, state = _facility_location(db_url, record.facility_id)
                alert, notification = _raise_clinic_alert(record, district, state)
        body["alert"] = jsonable_encoder(alert) if alert is not None else None
        body["notifications"] = notification
        return JSONResponse(content=body, status_code=status)

    @router.post("/clinic/reports/form", status_code=201)
    def post_report_form(data: ClinicReportFormIn):
        """File a report from the human form (Report screen).

        Accepts the form fields, resolves the facility, generates
        the exactly-once client_uuid, and files through the same
        submit_report() rules (deaths > cases -> 422, duplicate /
        implausible flags, is_test honoured). Returns the stored
        report plus the resolved facility_id, so the screen can
        show the report id it was filed under.
        """
        facility_id = _resolve_facility_id(db_url, data.facility.strip(),
                                           data.district.strip(),
                                           data.state.strip())
        inward = ClinicReportIn(
            facility_id=facility_id,
            reported_by=data.reporter_name.strip(),
            report_date=data.week,
            disease=data.disease,
            cases=data.cases,
            deaths=data.deaths,
            is_test=data.is_test,
            client_uuid=uuid.uuid4())
        out, _status = submit_report(store, inward, publish=publish)
        body = jsonable_encoder(out)
        body["facility_id_resolved"] = facility_id
        body["facility"] = data.facility.strip()
        body["district"] = data.district.strip()
        body["state"] = data.state.strip()
        record = store.get(out.id)
        alert = notification = None
        if record is not None:
            alert, notification = _raise_clinic_alert(
                record, data.district.strip(), data.state.strip())
        body["alert"] = jsonable_encoder(alert) if alert is not None else None
        body["notifications"] = notification
        return JSONResponse(content=body, status_code=201)

    @router.get("/clinic/reports")
    def list_reports(facility: int | None = Query(default=None),
                     disease: str | None = Query(default=None),
                     review_status: str | None = Query(default=None)):
        rows = store.list(facility_id=facility, disease=disease,
                          review_status=review_status)
        return {"reports": [_to_out(r) for r in rows], "count": len(rows)}

    @router.get("/clinic/reports/{report_id}")
    def get_report(report_id: int):
        record = store.get(report_id)
        if record is None:
            raise HTTPException(status_code=404, detail="report not found")
        return _to_out(record)

    return router
