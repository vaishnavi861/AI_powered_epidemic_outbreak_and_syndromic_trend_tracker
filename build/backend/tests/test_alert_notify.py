"""Tests for the shared alert notification dispatcher
(alert_notify.py, Dec 2026): every alert path — clinic,
forecast, bed, legacy, IDSP, escalation — notifies mail +
SMS through the SAME gate, in test mode (no network, nothing
sent). No real email or SMS is ever sent by these tests.

The one demo number (+919182986020, the user's own number)
is used here in test mode only, exactly as docs/EMAIL-SETUP.md
says: test-logged, provider never called.
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alert_notify import legacy_delivery_status, notify_alert, raise_idsp_alert  # noqa: E402
from alerts_engine import InMemoryAlertStore, upsert_alert  # noqa: E402
from sms_provider import InMemoryOutbox, SendingConfig  # noqa: E402


DEMO_NUMBER = "+919182986020"
DEMO_MAIL = "vaishnavia229@gmail.com"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SMS_TEST_MODE", "true")
    monkeypatch.setenv("EMAIL_TEST_MODE", "true")
    monkeypatch.setenv("SMS_PROVIDER", "mock")
    monkeypatch.setenv("ALERT_SMS_RECIPIENTS", DEMO_NUMBER)
    monkeypatch.setenv("ALERT_EMAIL_TO", DEMO_MAIL)
    monkeypatch.delenv("SMS_PAUSED", raising=False)


class FakeUserStore:
    """Minimal users table: two health-authority users, one viewer."""

    def list_users(self):
        return [
            {"email": "admin@example.in", "role": "admin", "active": True,
             "email_opt_out": False},
            {"email": "district@example.in", "role": "district_officer",
             "active": True, "email_opt_out": False},
            {"email": "viewer@example.in", "role": "viewer", "active": True,
             "email_opt_out": False},
        ]


def _alert(**over):
    a = {"id": 1, "district_name": "Pune", "state_ut": "Maharashtra",
         "disease": "Dengue", "period_start": "2026-12-14",
         "period_end": "2026-12-14", "level": "Urgent", "status": "new",
         "plain_reason": "60 cases today vs 10.0 average.",
         "counts_json": {"cases_today": 60, "threshold": 50},
         "data_dates": "2026-12-14..2026-12-20", "source": "clinic",
         "is_test": True}
    a.update(over)
    return a


# ---------------------------------------------------------------------------
# notify_alert — the shared gate
# ---------------------------------------------------------------------------

def test_urgent_clinic_test_alert_mails_ha_users_and_logs_sms():
    outbox = InMemoryOutbox()
    res = notify_alert(_alert(), user_store=FakeUserStore(),
                       outbox=outbox, config=SendingConfig())
    assert res["paused"] is False
    # Email: both health-authority users + the ALERT_EMAIL_TO
    # admin copy (deduped against the users — demo mail is not
    # a user here, so 3 recipients).
    assert len(res["email"]) == 3
    assert all(r["status"] == "test-logged" for r in res["email"])
    assert {r["recipient"] for r in res["email"]} == {
        "admin@example.in", "district@example.in", DEMO_MAIL}
    assert "viewer@example.in" not in {r["recipient"] for r in res["email"]}
    # SMS: Urgent only, to the one demo number, test-logged.
    assert len(res["sms"]) == 1
    assert res["sms"][0]["status"] == "test-logged"
    assert res["sms"][0]["recipient"] == "********6020"
    assert "60 cases" in res["sms"][0]["body"]


def test_warning_alert_gets_email_only_no_sms():
    outbox = InMemoryOutbox()
    res = notify_alert(_alert(level="Warning"), user_store=FakeUserStore(),
                       outbox=outbox, config=SendingConfig())
    assert len(res["email"]) == 3
    assert res["sms"] == []


def test_watch_alert_gets_email_only():
    res = notify_alert(_alert(level="Watch"), user_store=FakeUserStore(),
                       outbox=InMemoryOutbox(), config=SendingConfig())
    assert len(res["email"]) == 3
    assert res["sms"] == []


def test_paused_sending_logs_nothing():
    res = notify_alert(_alert(), user_store=FakeUserStore(),
                       outbox=InMemoryOutbox(),
                       config=SendingConfig(paused=True))
    assert res["paused"] is True
    assert res["sms"] == [] and res["email"] == []


def test_forecast_urgent_uses_probability_template_not_cases():
    outbox = InMemoryOutbox()
    alert = _alert(source="forecast", level="Urgent",
                   counts_json={"forecast_probability": 0.21,
                                "threshold": 0.10,
                                "model": "hgb_outbreak_prob_v1"})
    res = notify_alert(alert, user_store=FakeUserStore(),
                       outbox=outbox, config=SendingConfig())
    assert len(res["sms"]) == 1
    assert "0.21" in res["sms"][0]["body"]
    assert "? cases" not in res["sms"][0]["body"]
    assert res["sms"][0]["template_id"] == "ALERT_FORECAST_URGENT"


def test_bed_urgent_uses_bed_template():
    outbox = InMemoryOutbox()
    alert = _alert(disease="Beds", source="bed_report",
                   counts_json={"hospital_name": "DEMO Test Hospital Pune",
                                "total_beds": 100, "free_beds": 8,
                                "free_pct": 8.0, "threshold_pct": 10.0,
                                "reported_at": "2026-12-27T09:00"})
    res = notify_alert(alert, user_store=FakeUserStore(),
                       outbox=outbox, config=SendingConfig())
    assert len(res["sms"]) == 1
    assert "8 free beds of 100" in res["sms"][0]["body"]
    assert res["sms"][0]["template_id"] == "ALERT_BED_URGENT"


def test_legacy_delivery_status_shape():
    notification = notify_alert(_alert(), user_store=FakeUserStore(),
                                outbox=InMemoryOutbox(),
                                config=SendingConfig())
    status = legacy_delivery_status(_alert(), notification)
    assert status["channels"]["dashboard"]["status"] == "sent"
    assert status["channels"]["email"]["status"] == "test-logged"
    assert status["channels"]["sms"]["status"] == "test-logged"
    assert status["alert_id"] == 1 and status["is_test"] is True


# ---------------------------------------------------------------------------
# IDSP — the path that did not exist
# ---------------------------------------------------------------------------

def test_idsp_recent_row_raises_warning_and_notifies():
    store = InMemoryAlertStore()
    alert, created, notification = raise_idsp_alert(
        store, confirmed_cases=7, report_date=date.today(),
        district_id=1, district_name="Pune", state_ut="Maharashtra",
        user_store=FakeUserStore(), outbox=InMemoryOutbox(),
        config=SendingConfig())
    assert created is True and alert["level"] == "Warning"
    assert alert["source"] == "idsp"
    assert notification is not None
    assert len(notification["email"]) == 3
    # Warning: email only, no SMS.
    assert notification["sms"] == []


def test_idsp_old_row_capped_at_watch_never_urgent():
    store = InMemoryAlertStore()
    alert, created, _ = raise_idsp_alert(
        store, confirmed_cases=7,
        report_date=date.today() - timedelta(days=30),
        district_id=1, district_name="Pune", state_ut="Maharashtra",
        user_store=FakeUserStore(), outbox=InMemoryOutbox(),
        config=SendingConfig())
    assert alert["level"] == "Watch"


def test_idsp_repeat_row_updates_without_re_notifying():
    store = InMemoryAlertStore()
    outbox = InMemoryOutbox()
    _, created1, n1 = raise_idsp_alert(
        store, 7, date.today(), 1, "Pune", "Maharashtra",
        user_store=FakeUserStore(), outbox=outbox, config=SendingConfig())
    _, created2, n2 = raise_idsp_alert(
        store, 9, date.today(), 1, "Pune", "Maharashtra",
        user_store=FakeUserStore(), outbox=outbox, config=SendingConfig())
    assert created1 is True and created2 is False
    assert n1 is not None and n2 is None
    assert len(store.list_all()) == 1


# ---------------------------------------------------------------------------
# Clinic — reports now raise alerts
# ---------------------------------------------------------------------------

def _clinic_client(**store_kw):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from clinic import MemoryClinicStore, make_clinic_router
    app = FastAPI()
    app.include_router(make_clinic_router(
        MemoryClinicStore(), **store_kw))
    return TestClient(app)


def _form_body(**over):
    body = {"reporter_name": "Test Reporter", "facility": "PHC Test Pune",
            "district": "Pune", "state": "Maharashtra",
            "disease": "Dengue", "week": "2026-12-21", "cases": 60,
            "deaths": 0}
    body.update(over)
    return body


def test_clinic_form_60_cases_raises_urgent_alert_and_notifies():
    outbox = InMemoryOutbox()
    client = _clinic_client(alert_store=InMemoryAlertStore(),
                            outbox=outbox, config=SendingConfig(),
                            user_store=FakeUserStore())
    r = client.post("/clinic/reports/form", json=_form_body())
    assert r.status_code == 201, r.text
    assert r.json()["alert"] is not None
    assert r.json()["alert"]["level"] == "Urgent"
    assert r.json()["alert"]["source"] == "clinic"
    notes = r.json()["notifications"]
    assert notes is not None
    assert len(notes["email"]) == 3
    assert len(notes["sms"]) == 1
    assert notes["sms"][0]["status"] == "test-logged"


def test_clinic_form_7_cases_raises_watch_email_only():
    client = _clinic_client(alert_store=InMemoryAlertStore(),
                            outbox=InMemoryOutbox(),
                            config=SendingConfig(),
                            user_store=FakeUserStore())
    r = client.post("/clinic/reports/form", json=_form_body(cases=7))
    # 7 cases, no history: Watch (>= 5) — an alert DOES fire at
    # Watch level, email only. Below 5 cases nothing fires.
    assert r.json()["alert"] is not None
    assert r.json()["alert"]["level"] == "Watch"
    assert r.json()["notifications"]["sms"] == []


def test_clinic_form_3_cases_raises_no_alert():
    client = _clinic_client(alert_store=InMemoryAlertStore(),
                            outbox=InMemoryOutbox(),
                            config=SendingConfig(),
                            user_store=FakeUserStore())
    r = client.post("/clinic/reports/form", json=_form_body(cases=3))
    assert r.json()["alert"] is None
    assert r.json()["notifications"] is None


def test_clinic_no_alert_store_files_report_only():
    # Backwards compatible: routers wired without an alert
    # store behave exactly as before.
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from clinic import MemoryClinicStore, make_clinic_router
    app = FastAPI()
    app.include_router(make_clinic_router(MemoryClinicStore()))
    r = TestClient(app).post("/clinic/reports/form", json=_form_body())
    assert r.status_code == 201
    assert r.json()["alert"] is None


# ---------------------------------------------------------------------------
# Escalation — re-notifies through the shared gate
# ---------------------------------------------------------------------------

def test_escalation_check_re_notifies_through_shared_gate():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from alerts_api import create_alerts_router
    store = InMemoryAlertStore()
    outbox = InMemoryOutbox()
    upsert_alert(store, **{"district_id": 1, "district_name": "Pune",
                           "state_ut": "Maharashtra", "disease": "Dengue",
                           "period_start": "2026-12-14",
                           "period_end": "2026-12-14", "level": "Urgent",
                           "plain_reason": "60 cases.", "counts_json": {},
                           "data_dates": "2026-12-14", "source": "clinic",
                           "is_test": True})
    alert = store.list_all()[0]
    store.update(alert["id"], {"level": "Urgent"})
    store.alerts[alert["id"]]["created_at"] = (
        datetime.now(timezone.utc) - timedelta(hours=3))
    app = FastAPI()
    app.include_router(create_alerts_router(
        store, outbox, user_store=FakeUserStore()))
    r = TestClient(app).post("/alerts/v2/escalation-check?role=admin")
    assert r.status_code == 200
    assert r.json()["escalated"][0]["alert_id"] == alert["id"]
    assert r.json()["test_mode"] is True
    records = outbox.list(alert_id=alert["id"])
    # Re-notification: SMS (Urgent) + email to the HA users,
    # all test-logged in test mode — not a hand-written fake.
    assert any(rec["status"] == "test-logged" and rec["channel"] == "sms"
               for rec in records)
    assert any(rec["status"] == "test-logged" and rec["channel"] == "email"
               for rec in records)
