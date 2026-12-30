"""Alert emails to ALL health-authority users (Dec 2026).

"Not only one mail — anyone who joins as health authority role
they should get emails."

Run from build/backend:
    python -m pytest tests/test_health_authority_emails.py -v

No network, no SMTP login, no real email or SMS: live-mode paths
use a stubbed smtplib.SMTP, and test mode asserts the stub is
never even constructed. The one phone number used here is the
user's own number for the one-number demo, +919182986020 —
test-mode verification only, never a real send.
"""

import os
import sys
from datetime import date, datetime, timezone

import pytest
import smtplib
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alerts_engine import InMemoryAlertStore  # noqa: E402
from auth_users import (  # noqa: E402
    HEALTH_AUTHORITY_ROLES,
    InMemoryUserStore,
    User,
    hash_password,
    register_user,
)
from bed_reports import InMemoryBedStore, create_bed_reports_router  # noqa: E402
from email_provider import (  # noqa: E402
    HEALTH_AUTHORITY_EMAIL_ROLES,
    InMemoryEmailOutbox,
    get_alert_email_recipients,
    mask_email,
    resolve_health_authority_email_recipients,
    send_alert_email_to_health_authorities,
)
from sms_provider import get_single_sms_recipient, send_sms  # noqa: E402
from sms_provider import InMemoryOutbox as SmsOutbox  # noqa: E402

EMAIL_VARS = ("EMAIL_TEST_MODE", "SMTP_HOST", "SMTP_PORT", "SMTP_USER",
              "SMTP_PASSWORD", "SMTP_USE_TLS", "SMTP_FROM",
              "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO",
              "ALERT_EMAIL_RECIPIENTS", "ALERT_SMS_RECIPIENTS",
              "SMS_TEST_MODE", "SMS_PROVIDER", "MSG91_AUTH_KEY",
              "SMS_SENDER_ID")

# The user's own number for the one-number demo (10-digit Indian
# mobile 9182986020 -> E.164 +919182986020). Test-mode
# verification only — no real SMS is ever sent to it here.
USER_NUMBER = "+919182986020"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in EMAIL_VARS:
        monkeypatch.delenv(name, raising=False)


def _admin():
    return User(email="admin@example.in", name="Admin",
                password_hash="x", role="admin")


def _store_with_users():
    """In-memory user store with one of each kind of user."""
    store = InMemoryUserStore()
    admin = _admin()
    for email, name, role, kwargs in [
            ("admin@example.in", "Admin", "admin", {}),
            ("state@example.in", "State Officer", "state_officer",
             {"state_ut": "Maharashtra"}),
            ("district@example.in", "District Officer", "district_officer",
             {"district": "Pune", "state_ut": "Maharashtra"}),
            ("clinic@example.in", "Clinic Staff", "clinic_staff",
             {"district": "Pune", "state_ut": "Maharashtra"}),
            ("viewer@example.in", "Viewer", "viewer", {}),
            ("inactive@example.in", "Inactive Officer", "district_officer",
             {"district": "Nagpur", "state_ut": "Maharashtra"}),
            ("optedout@example.in", "Opted Out", "state_officer",
             {"state_ut": "Telangana"}),
            ("dupe@example.in", "Dupe", "district_officer",
             {"district": "Pune", "state_ut": "Maharashtra"}),
    ]:
        user = register_user(store, admin=admin, email=email, name=name,
                             password="Password123", role=role, **kwargs)
        if email == "inactive@example.in":
            store.update_user(email, active=False)
        if email == "optedout@example.in":
            store.set_email_opt_out(email, True)
    return store


def _pune_alert(**over):
    alert = {"id": 1, "district_id": 422, "district_name": "Pune",
             "state_ut": "Maharashtra", "disease": "Dengue",
             "period_start": date(2026, 12, 14),
             "period_end": date(2026, 12, 20), "level": "Urgent",
             "plain_reason": "60 cases today vs 10.0 average.",
             "counts_json": {"cases_today": 60, "baseline_4w_avg": 10.0,
                             "threshold": 50},
             "data_dates": "2026-12-14..2026-12-20",
             "source": "clinic", "is_test": True}
    alert.update(over)
    return alert


def _refuse_smtp(*args, **kwargs):
    raise AssertionError("smtplib.SMTP must never be called in this test")


# ---------------------------------------------------------------------------
# The role list
# ---------------------------------------------------------------------------

def test_health_authority_roles_are_the_four_officer_roles():
    assert set(HEALTH_AUTHORITY_ROLES) == {
        "admin", "state_officer", "district_officer", "clinic_staff"}
    assert "viewer" not in HEALTH_AUTHORITY_ROLES
    assert set(HEALTH_AUTHORITY_EMAIL_ROLES) == set(HEALTH_AUTHORITY_ROLES)


# ---------------------------------------------------------------------------
# resolve_health_authority_email_recipients: who gets it, who does not
# ---------------------------------------------------------------------------

def test_multiple_health_authority_recipients():
    store = _store_with_users()
    recipients, skipped = resolve_health_authority_email_recipients(
        store.list_users())
    assert recipients == ["admin@example.in", "clinic@example.in",
                          "district@example.in", "dupe@example.in",
                          "state@example.in"]
    reasons = {s["email"]: s["reason"] for s in skipped}
    assert reasons["v***@example.in"] == "viewer — not a health-authority role"
    assert reasons["i***@example.in"] == "inactive account"
    assert reasons["o***@example.in"] == "opted out of alert emails"


def test_viewer_excluded():
    recipients, _ = resolve_health_authority_email_recipients(
        [{"email": "viewer@example.in", "role": "viewer", "active": True}])
    assert recipients == []


def test_opted_out_excluded():
    recipients, skipped = resolve_health_authority_email_recipients(
        [{"email": "officer@example.in", "role": "district_officer",
          "active": True, "email_opt_out": True}])
    assert recipients == []
    assert skipped[0]["reason"] == "opted out of alert emails"


def test_inactive_excluded():
    recipients, skipped = resolve_health_authority_email_recipients(
        [{"email": "officer@example.in", "role": "state_officer",
          "active": False}])
    assert recipients == []
    assert skipped[0]["reason"] == "inactive account"


def test_no_email_excluded():
    recipients, skipped = resolve_health_authority_email_recipients(
        [{"email": "", "role": "admin", "active": True},
         {"email": "not-an-address", "role": "admin", "active": True}])
    assert recipients == []
    assert all(s["reason"] == "no valid email address" for s in skipped)


def test_duplicate_emails_deduped_case_insensitively():
    recipients, _ = resolve_health_authority_email_recipients(
        [{"email": "Officer@Example.in", "role": "admin", "active": True},
         {"email": "officer@example.in", "role": "state_officer",
          "active": True},
         {"email": " officer@example.in ", "role": "district_officer",
          "active": True}],
        extra_emails=["OFFICER@example.in", "vaishnavia229@gmail.com"])
    assert recipients == ["officer@example.in", "vaishnavia229@gmail.com"]


def test_mask_email_never_shows_full_address():
    assert mask_email("vaishnavia229@gmail.com") == "v***@gmail.com"
    assert mask_email("a@b.in") == "a***@b.in"
    assert "vaishnavia229" not in mask_email("vaishnavia229@gmail.com")


# ---------------------------------------------------------------------------
# Role change / opt-out take effect on the next alert
# ---------------------------------------------------------------------------

def test_role_change_to_viewer_stops_emails():
    store = _store_with_users()
    assert "district@example.in" in resolve_health_authority_email_recipients(
        store.list_users())[0]
    store.update_user("district@example.in", role="viewer")
    assert "district@example.in" not in resolve_health_authority_email_recipients(
        store.list_users())[0]


def test_role_change_to_health_authority_starts_emails():
    store = _store_with_users()
    assert "viewer@example.in" not in resolve_health_authority_email_recipients(
        store.list_users())[0]
    store.update_user("viewer@example.in", role="district_officer",
                      district="Pune", state_ut="Maharashtra")
    assert "viewer@example.in" in resolve_health_authority_email_recipients(
        store.list_users())[0]


def test_opt_out_then_opt_back_in():
    store = _store_with_users()
    store.set_email_opt_out("state@example.in", True)
    assert "state@example.in" not in resolve_health_authority_email_recipients(
        store.list_users())[0]
    store.set_email_opt_out("state@example.in", False)
    assert "state@example.in" in resolve_health_authority_email_recipients(
        store.list_users())[0]


def test_new_health_authority_user_is_a_recipient_at_once():
    store = _store_with_users()
    register_user(store, admin=_admin(), email="new.officer@example.in",
                  name="New Officer", password="Password123",
                  role="district_officer", district="Satara",
                  state_ut="Maharashtra")
    assert "new.officer@example.in" in resolve_health_authority_email_recipients(
        store.list_users())[0]
    # And a new viewer is not.
    register_user(store, admin=_admin(), email="new.viewer@example.in",
                  name="New Viewer", password="Password123", role="viewer")
    assert "new.viewer@example.in" not in resolve_health_authority_email_recipients(
        store.list_users())[0]


def test_update_user_rejects_bad_role_and_scope():
    store = _store_with_users()
    with pytest.raises(ValueError, match="Unknown role"):
        store.update_user("district@example.in", role="superuser")
    with pytest.raises(ValueError, match="needs a district"):
        # viewer has no district: promoting them to clinic_staff
        # without one must fail. (Passing district=None for a user
        # who already HAS a district means "keep it", not "clear it".)
        store.update_user("viewer@example.in", role="clinic_staff")
    with pytest.raises(ValueError, match="No user"):
        store.update_user("nobody@example.in", role="viewer")
    with pytest.raises(ValueError, match="No user"):
        store.set_email_opt_out("nobody@example.in", True)


# ---------------------------------------------------------------------------
# get_alert_email_recipients with a user store
# ---------------------------------------------------------------------------

def test_get_recipients_with_store_merges_users_and_env_copy(monkeypatch):
    store = _store_with_users()
    monkeypatch.setenv("ALERT_EMAIL_TO", "extra-admin@example.in")
    recipients = get_alert_email_recipients(user_store=store)
    assert "admin@example.in" in recipients
    assert "state@example.in" in recipients
    assert "viewer@example.in" not in recipients
    assert "extra-admin@example.in" in recipients
    assert len(recipients) == len(set(recipients))


def test_get_recipients_with_empty_store_falls_back_to_env_default():
    store = InMemoryUserStore()
    assert get_alert_email_recipients(user_store=store) == [
        "vaishnavia229@gmail.com"]


def test_get_recipients_without_store_is_env_only_as_before(monkeypatch):
    assert get_alert_email_recipients() == ["vaishnavia229@gmail.com"]
    monkeypatch.setenv("ALERT_EMAIL_TO", "a@example.in, b@example.in")
    assert get_alert_email_recipients() == ["a@example.in", "b@example.in"]


# ---------------------------------------------------------------------------
# Test mode: all recipients logged, SMTP never touched
# ---------------------------------------------------------------------------

def test_test_mode_logs_all_recipients_and_never_touches_smtp(monkeypatch):
    monkeypatch.setattr("smtplib.SMTP", _refuse_smtp)
    store = _store_with_users()
    box = InMemoryEmailOutbox()
    records, summary = send_alert_email_to_health_authorities(
        _pune_alert(), user_store=store, outbox=box)
    assert len(records) == 5
    assert summary["recipient_count"] == 5
    assert all(r["status"] == "test-logged" for r in records)
    assert sorted(r["recipient"] for r in records) == [
        "admin@example.in", "clinic@example.in", "district@example.in",
        "dupe@example.in", "state@example.in"]
    # Masked in the summary — no full address list in logs.
    assert summary["recipients_masked"] == [
        "a***@example.in", "c***@example.in", "d***@example.in",
        "d***@example.in", "s***@example.in"]
    assert any(s["reason"] == "viewer — not a health-authority role"
               for s in summary["skipped"])
    assert "vaishnavia229" not in str(summary["recipients_masked"])


# ---------------------------------------------------------------------------
# Live mode (stubbed SMTP): one record per recipient
# ---------------------------------------------------------------------------

def _fake_smtp_class():
    state = {"instances": []}

    class FakeSMTP:
        def __init__(self, host, port, timeout=30):
            self.host = host
            self.port = port
            self.sent = []
            state["instances"].append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            self.sent.append(msg)

    FakeSMTP.state = state
    return FakeSMTP


def test_live_mode_one_record_per_recipient(monkeypatch):
    monkeypatch.setenv("EMAIL_TEST_MODE", "0")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_USER", "tracker.demo@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    fake = _fake_smtp_class()
    monkeypatch.setattr("smtplib.SMTP", fake)
    store = _store_with_users()
    box = InMemoryEmailOutbox()
    records, summary = send_alert_email_to_health_authorities(
        _pune_alert(is_test=False), user_store=store, outbox=box,
        sleep=lambda s: None)
    assert len(records) == 5
    assert all(r["status"] == "sent" for r in records)
    assert all(r["attempts"] == 1 for r in records)
    sent_to = sorted(m["To"] for inst in fake.state["instances"]
                     for m in inst.sent)
    assert sent_to == ["admin@example.in", "clinic@example.in",
                       "district@example.in", "dupe@example.in",
                       "state@example.in"]
    assert summary["recipient_count"] == 5


# ---------------------------------------------------------------------------
# Bed alerts: health-authority users get the email too
# ---------------------------------------------------------------------------

def _admin_caller():
    return {"role": "admin", "district": None, "state": None,
            "username": "admin@test.local"}


def _bed_client(store=None, alert_store=None, outbox=None,
                health_authority_emails=None):
    store = store or InMemoryBedStore({("maharashtra", "pune"): 422})
    alert_store = alert_store or InMemoryAlertStore()
    outbox = outbox or SmsOutbox()
    app = FastAPI()
    app.include_router(create_bed_reports_router(
        store, alert_store=alert_store, outbox=outbox,
        caller_dep=_admin_caller,
        health_authority_emails=health_authority_emails))
    return TestClient(app), store, alert_store, outbox


def _bed_report(**over):
    body = {"hospital_name": "Test General Hospital", "district": "Pune",
            "state": "Maharashtra", "total_beds": 100, "free_beds": 4,
            "icu_free_beds": 1, "reported_at": "2026-12-26T09:00:00+00:00",
            "reported_by": "Duty officer", "is_test": True}
    body.update(over)
    return body


def test_bed_alert_emails_all_health_authority_users():
    store = _store_with_users()
    client, bed_store, alerts, outbox = _bed_client(
        health_authority_emails=lambda: get_alert_email_recipients(
            user_store=store))
    r = client.post("/api/v2/bed-reports", json=_bed_report())
    assert r.status_code == 201, r.text
    # 5 health-authority users, no district recipient configured.
    assert r.json()["notifications"]["email"] == 5
    assert r.json()["notifications"]["sms"] == 0
    emailed = [rec for rec in outbox.list()
               if rec["channel"] == "email"]
    assert sorted(rec["recipient"] for rec in emailed) == [
        "admin@example.in", "clinic@example.in", "district@example.in",
        "dupe@example.in", "state@example.in"]
    assert all(rec["status"] == "test-logged" for rec in emailed)


def test_bed_alert_merges_district_and_health_authority_emails():
    store = _store_with_users()
    client, bed_store, alerts, outbox = _bed_client(
        health_authority_emails=lambda: get_alert_email_recipients(
            user_store=store))
    bed_store.recipients.append(
        {"name": "District Officer", "phone": "+919999999999",
         "email": "district@example.in", "consent": True,
         "opted_out": False, "verified": True,
         "state_ut": "Maharashtra", "district_name": "Pune"})
    r = client.post("/api/v2/bed-reports", json=_bed_report())
    assert r.status_code == 201, r.text
    # district@example.in is in BOTH lists — emailed once, not twice.
    assert r.json()["notifications"]["email"] == 5
    emailed = [rec for rec in outbox.list() if rec["channel"] == "email"]
    assert len(emailed) == 5
    assert r.json()["notifications"]["sms"] == 1


def test_bed_alert_broken_user_lookup_still_emails_district():
    client, bed_store, alerts, outbox = _bed_client(
        health_authority_emails=lambda: (_ for _ in ()).throw(
            RuntimeError("users table down")))
    bed_store.recipients.append(
        {"name": "District Officer", "phone": "+919999999999",
         "email": "officer@example.in", "consent": True,
         "opted_out": False, "verified": True,
         "state_ut": "Maharashtra", "district_name": "Pune"})
    r = client.post("/api/v2/bed-reports", json=_bed_report())
    assert r.status_code == 201, r.text
    assert r.json()["notifications"]["email"] == 1


# ---------------------------------------------------------------------------
# One phone number: +919182986020, test-mode verification only
# ---------------------------------------------------------------------------

def test_one_number_is_the_users_own_number(monkeypatch):
    monkeypatch.setenv("ALERT_SMS_RECIPIENTS", USER_NUMBER)
    number, note = get_single_sms_recipient()
    assert number == "+919182986020"
    assert "One SMS recipient" in note


def test_one_number_sms_test_logged_never_sent(monkeypatch):
    """The one-number demo: send_sms in test mode logs only.
    No provider is called, no real SMS goes to +919182986020 —
    a real send still needs her explicit go-ahead, MSG91
    credentials and DLT approval."""
    monkeypatch.setenv("SMS_TEST_MODE", "true")
    box = SmsOutbox()
    rec = send_sms(USER_NUMBER, "ALERT_URGENT", "EPIDEM",
                   "TEST ALERT URGENT: Dengue surge in Pune, week of "
                   "2026-12-14. 60 cases, above the alert level of 50. "
                   "This is TEST data, not a real outbreak. "
                   "Check the tracker dashboard immediately.",
                   params={"disease": "Dengue", "district": "Pune",
                           "week": "2026-12-14", "cases": "60",
                           "threshold": "50"},
                   alert_id=1, is_test=True, outbox=box,
                   sleep=lambda s: None)
    assert rec["status"] == "test-logged"
    assert rec["recipient"] == "********6020"
    assert box.list() == [rec]
