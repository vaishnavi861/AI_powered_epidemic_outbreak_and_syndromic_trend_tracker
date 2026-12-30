"""Free email alerts (Gmail SMTP) — tests.

No network, no SMTP login, no real email: live-mode paths use a
stubbed smtplib.SMTP, and test mode asserts the stub is never
even constructed. Run from build/backend:
    python -m pytest tests/test_email_alerts.py -v
"""

from datetime import date

import pytest
import smtplib

from email_provider import (
    DEFAULT_ALERT_EMAIL_TO,
    format_alert_email,
    get_alert_email_recipients,
    InMemoryEmailOutbox,
    is_test_mode,
    make_email_fallback,
    send_alert_email,
    send_email,
    smtp_config_status,
    validate_smtp_config,
)
from sms_provider import (
    get_alert_sms_recipients,
    get_single_sms_recipient,
    InMemoryOutbox,
    send_alert_sms,
)

EMAIL_VARS = ("EMAIL_TEST_MODE", "SMTP_HOST", "SMTP_PORT", "SMTP_USER",
              "SMTP_PASSWORD", "SMTP_USE_TLS", "SMTP_FROM",
              "ALERT_EMAIL_FROM", "ALERT_EMAIL_TO",
              "ALERT_EMAIL_RECIPIENTS", "ALERT_SMS_RECIPIENTS")


@pytest.fixture(autouse=True)
def clean_email_env(monkeypatch):
    """Every test starts with no email/SMS env at all."""
    for name in EMAIL_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def live_email_env(monkeypatch):
    """Live-mode env with dummy Gmail credentials (stubbed SMTP)."""
    monkeypatch.setenv("EMAIL_TEST_MODE", "0")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USER", "tracker.demo@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setenv("ALERT_EMAIL_FROM", "tracker.demo@gmail.com")


def _pune_alert(**over):
    """The Pune TEST alert used everywhere: 60 Dengue cases in the
    week of 2026-12-14, Urgent, TEST data only."""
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


def _fake_smtp_class(failures=0, fail_on="send", fail_exc=None):
    """A stub smtplib.SMTP: fails ``failures`` times, then works.
    ``fail_on`` is "send" (send_message raises) or "login"
    (login raises ``fail_exc``). Records every instance."""
    state = {"calls": 0, "instances": []}

    class FakeSMTP:
        def __init__(self, host, port, timeout=30):
            self.host = host
            self.port = port
            self.starttls_called = False
            self.login_called = False
            self.sent = []
            state["instances"].append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            self.starttls_called = True

        def login(self, user, password):
            self.login_called = True
            if fail_on == "login" and state["calls"] < failures:
                state["calls"] += 1
                raise fail_exc or smtplib.SMTPException("login failed")

        def send_message(self, msg):
            state["calls"] += 1
            if fail_on == "send" and state["calls"] <= failures:
                raise smtplib.SMTPException("simulated SMTP failure")
            self.sent.append(msg)

    FakeSMTP.state = state
    return FakeSMTP


def _refuse_smtp(*args, **kwargs):
    raise AssertionError("smtplib.SMTP must never be called in this test")


# ---------------------------------------------------------------------------
# Test mode
# ---------------------------------------------------------------------------

def test_test_mode_logs_only_and_never_touches_smtp(monkeypatch):
    """Default env (no EMAIL_TEST_MODE set) is test mode: the
    record is test-logged and smtplib.SMTP is never constructed."""
    monkeypatch.setattr("smtplib.SMTP", _refuse_smtp)
    assert is_test_mode() is True
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=True, outbox=box)
    assert rec["status"] == "test-logged"
    assert rec["attempts"] == 0
    assert box.list() == [rec]


def test_test_mode_flag_true_beats_live_credentials(monkeypatch,
                                                    live_email_env):
    """EMAIL_TEST_MODE=true with real-looking credentials still
    logs only — the flag wins over the credentials."""
    monkeypatch.setenv("EMAIL_TEST_MODE", "true")
    monkeypatch.setattr("smtplib.SMTP", _refuse_smtp)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box)
    assert rec["status"] == "test-logged"


def test_test_alert_always_test_logged_even_in_live_env(monkeypatch,
                                                        live_email_env):
    """A TEST alert (is_test=True) never sends, even when the
    deployment is in live mode — the alert flag wins."""
    monkeypatch.setattr("smtplib.SMTP", _refuse_smtp)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=True, outbox=box)
    assert rec["status"] == "test-logged"


# ---------------------------------------------------------------------------
# Fail fast: live mode without credentials
# ---------------------------------------------------------------------------

def test_live_mode_without_credentials_fails_safe(monkeypatch):
    """EMAIL_TEST_MODE=false but no SMTP credentials: a FAILED
    record in plain language — never a misleading test-logged
    record, and SMTP is never touched."""
    monkeypatch.setenv("EMAIL_TEST_MODE", "0")
    monkeypatch.setattr("smtplib.SMTP", _refuse_smtp)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box)
    assert rec["status"] == "failed"
    assert "SMTP not configured" in rec["note"]
    assert "nothing was sent" in rec["note"]


def test_bad_email_address_raises():
    with pytest.raises(ValueError, match="Bad email address"):
        send_email("not-an-address", "Subject", "Body", is_test=True)


# ---------------------------------------------------------------------------
# Live mode (stubbed SMTP — no network)
# ---------------------------------------------------------------------------

def test_live_send_succeeds_first_try(monkeypatch, live_email_env):
    fake = _fake_smtp_class()
    monkeypatch.setattr("smtplib.SMTP", fake)
    box = InMemoryEmailOutbox()
    rec = send_email("vaishnavia229@gmail.com", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert rec["attempts"] == 1
    assert len(fake.state["instances"]) == 1
    server = fake.state["instances"][0]
    assert server.host == "smtp.gmail.com"
    assert server.port == 587
    assert server.starttls_called is True
    assert server.login_called is True
    assert len(server.sent) == 1
    assert server.sent[0]["To"] == "vaishnavia229@gmail.com"


def test_live_send_retries_then_succeeds(monkeypatch, live_email_env):
    fake = _fake_smtp_class(failures=1)
    monkeypatch.setattr("smtplib.SMTP", fake)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert rec["attempts"] == 2


def test_live_send_fails_after_3_attempts(monkeypatch, live_email_env):
    fake = _fake_smtp_class(failures=99)
    monkeypatch.setattr("smtplib.SMTP", fake)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert rec["attempts"] == 3
    assert "after 3 attempts" in rec["note"]


def test_auth_error_535_explained_in_plain_language(monkeypatch,
                                                    live_email_env):
    """Gmail 535 means a wrong App Password (or the normal
    password used instead of one) — the note must say so."""
    exc = smtplib.SMTPAuthenticationError(
        535, b"5.7.8 Username and Password not accepted.")
    fake = _fake_smtp_class(failures=99, fail_on="login", fail_exc=exc)
    monkeypatch.setattr("smtplib.SMTP", fake)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert "535" in rec["note"]
    assert "App Password" in rec["note"]
    assert "2-Step Verification" in rec["note"]


def test_connection_error_explained_in_plain_language(monkeypatch,
                                                      live_email_env):
    def _refused(*args, **kwargs):
        raise ConnectionRefusedError("connection refused")

    monkeypatch.setattr("smtplib.SMTP", _refused)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert "Could not reach the mail server" in rec["note"]


def test_tls_off_skips_starttls(monkeypatch, live_email_env):
    monkeypatch.setenv("SMTP_USE_TLS", "0")
    fake = _fake_smtp_class()
    monkeypatch.setattr("smtplib.SMTP", fake)
    box = InMemoryEmailOutbox()
    rec = send_email("officer@example.in", "Subject", "Body",
                     alert_id=1, is_test=False, outbox=box,
                     sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert fake.state["instances"][0].starttls_called is False


# ---------------------------------------------------------------------------
# Config validation
# ---------------------------------------------------------------------------

def test_validate_smtp_config_names_missing_fields():
    ok, missing, note = validate_smtp_config()
    assert ok is False
    assert missing == ["SMTP_HOST (e.g. smtp.gmail.com)",
                       "SMTP_USER (your Gmail address)",
                       "SMTP_PASSWORD (a Gmail App Password, NOT your normal password — "
                       "see docs/EMAIL-SETUP.md)"]
    assert "No email sent" in note


def test_validate_smtp_config_complete(monkeypatch, live_email_env):
    ok, missing, note = validate_smtp_config()
    assert ok is True
    assert missing == []


def test_smtp_config_status_never_leaks_password(monkeypatch,
                                                live_email_env):
    status = smtp_config_status()
    assert status["configured"] is True
    assert status["test_mode"] is False
    assert "abcd efgh ijkl mnop" not in str(status)
    assert "mnop" not in str(status)
    assert status["recipients"] == [DEFAULT_ALERT_EMAIL_TO]


# ---------------------------------------------------------------------------
# Recipients: one email (demo default), one phone number
# ---------------------------------------------------------------------------

def test_default_email_recipient_is_demo_address():
    """No ALERT_EMAIL_TO set: the demo default is the user's own
    alert address — one recipient, and test mode still blocks
    any send."""
    assert get_alert_email_recipients() == ["vaishnavia229@gmail.com"]


def test_env_email_recipient_wins_over_default(monkeypatch):
    monkeypatch.setenv("ALERT_EMAIL_TO",
                       "officer@example.in, second@example.in")
    assert get_alert_email_recipients() == ["officer@example.in",
                                            "second@example.in"]


def test_single_sms_recipient_none_one_many(monkeypatch):
    number, note = get_single_sms_recipient()
    assert number is None
    assert "No SMS number configured" in note

    monkeypatch.setenv("ALERT_SMS_RECIPIENTS", "+919876543210")
    number, note = get_single_sms_recipient()
    assert number == "+919876543210"
    assert "One SMS recipient" in note

    monkeypatch.setenv("ALERT_SMS_RECIPIENTS",
                       "+919876543210,+919123456780")
    number, note = get_single_sms_recipient()
    assert number is None
    assert "ONE number only" in note


def test_single_sms_recipient_bad_number(monkeypatch):
    monkeypatch.setenv("ALERT_SMS_RECIPIENTS", "9876543210")
    number, note = get_single_sms_recipient()
    assert number is None
    assert "E.164" in note


def test_get_alert_sms_recipients_skips_bad_entries(monkeypatch):
    monkeypatch.setenv("ALERT_SMS_RECIPIENTS",
                       "+919876543210, not-a-number, +919123456780")
    assert get_alert_sms_recipients() == ["+919876543210",
                                          "+919123456780"]
    monkeypatch.delenv("ALERT_SMS_RECIPIENTS")
    assert get_alert_sms_recipients() == []


# ---------------------------------------------------------------------------
# The Pune TEST alert, end to end, in test mode
# ---------------------------------------------------------------------------

def test_pune_test_alert_email_verbatim():
    """The exact TEST email for the Pune 60-case Urgent alert —
    subject and body, word for word. This is the text the one
    real test will send (to the demo address, in test mode it
    is only logged)."""
    alert = _pune_alert()
    subject, body = format_alert_email(alert, is_test=True)
    assert subject == ("TEST ALERT — Urgent: Dengue in Pune, Maharashtra "
                       "(week of 2026-12-14)")
    assert "60 cases today vs 10.0 average." in body
    assert "Level: Urgent" in body
    assert "District: Pune, Maharashtra" in body
    assert "Disease: Dengue" in body
    assert "Week: 2026-12-14" in body
    assert "This is TEST data, not a real outbreak." in body
    assert "Act: open the tracker dashboard" in body

    box = InMemoryEmailOutbox()
    recs = send_alert_email(alert, [DEFAULT_ALERT_EMAIL_TO], outbox=box)
    assert len(recs) == 1
    assert recs[0]["status"] == "test-logged"
    assert recs[0]["recipient"] == "vaishnavia229@gmail.com"
    assert recs[0]["subject"] == subject
    assert recs[0]["body"] == body
    assert recs[0]["is_test"] is True


def test_bed_alert_email_subject_carries_bed_numbers():
    alert = _pune_alert(
        disease="Beds",
        counts_json={"hospital_name": "DEMO Test Hospital Pune",
                     "free_beds": 8, "total_beds": 100})
    subject, _ = format_alert_email(alert, is_test=True)
    assert subject == ("TEST ALERT — Urgent: Beds at DEMO Test Hospital Pune, "
                       "Pune, Maharashtra (8 free of 100, reported 2026-12-14)")


# ---------------------------------------------------------------------------
# SMS failure falls back to a REAL email (not just a lambda in tests)
# ---------------------------------------------------------------------------

class _FailingProvider:
    """Counts calls; always fails. Never touches a network."""
    name = "fake-fail"

    def __init__(self):
        self.calls = 0

    def send(self, to, template_id, sender_id, body):
        self.calls += 1
        return {"status": "failed", "provider": "fake-fail",
                "error": "simulated provider failure"}


def test_sms_failure_falls_back_to_real_email(monkeypatch):
    """MSG91/Gupshup down: send_alert_sms retries 3 times, then
    the email fallback sends the formatted alert email to the
    demo address. This uses a NON-test alert for the plumbing
    (a TEST alert can never leave test mode by design), while
    EMAIL_TEST_MODE is still on by default — so the email is
    test-logged here, through the real fallback path."""
    monkeypatch.setenv("SMS_TEST_MODE", "0")
    monkeypatch.setenv("MSG91_AUTH_KEY", "dummy-key-for-tests")
    monkeypatch.setenv("SMS_SENDER_ID", "EPIDEM")
    alert = _pune_alert(is_test=False)
    sms_box = InMemoryOutbox()
    email_box = InMemoryEmailOutbox()
    provider = _FailingProvider()
    fallback = make_email_fallback(alert,
                                   recipients=[DEFAULT_ALERT_EMAIL_TO],
                                   outbox=email_box)
    recs = send_alert_sms(
        alert, [{"phone": "+919876543210", "email": DEFAULT_ALERT_EMAIL_TO,
                 "consent": True, "opted_out": False, "verified": True}],
        "ALERT_URGENT", outbox=sms_box, provider=provider,
        email_fallback=fallback, sleep=lambda s: None)
    assert provider.calls == 3
    assert recs[0]["status"] == "failed"
    assert recs[0]["attempts"] == 3
    assert "Email fallback attempted" in recs[0]["note"]
    emailed = email_box.list()
    assert len(emailed) == 1
    assert emailed[0]["status"] == "test-logged"
    assert emailed[0]["channel"] == "email"
    assert emailed[0]["recipient"] == "vaishnavia229@gmail.com"
    assert emailed[0]["subject"] == (
        "OUTBREAK ALERT — Urgent: Dengue in Pune, Maharashtra "
        "(week of 2026-12-14)")
