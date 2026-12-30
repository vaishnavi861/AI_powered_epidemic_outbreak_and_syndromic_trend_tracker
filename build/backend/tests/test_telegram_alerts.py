"""Tests for the Telegram alert channel (Dec 2026) — the FREE
phone channel that replaces MSG91 as the default.

Telegram Bot API is free: no per-message charge, no DLT, no
credits. Tests run in test mode (no network, nothing sent) —
live sends use a fake provider, never the real Telegram API.
No real Telegram message is ever sent by these tests.

The one demo chat id here is a placeholder number for test
mode only, exactly like the demo phone number in
test_alert_notify.py: test-logged, provider never called.
"""

import io
import json
import os
import sys
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from alert_notify import legacy_delivery_status, notify_alert  # noqa: E402
from sms_provider import InMemoryOutbox, SendingConfig  # noqa: E402
from telegram_provider import (  # noqa: E402
    TelegramProvider,
    get_single_telegram_chat_id,
    get_telegram_chat_ids,
    is_test_mode,
    send_alert_telegram,
    send_telegram,
    telegram_configured,
    telegram_recipients_for_alert,
)

DEMO_CHAT_ID = "123456789"
DEMO_MAIL = "vaishnavia229@gmail.com"
FAKE_TOKEN = "123456:FAKE-TOKEN-FOR-TESTS-ONLY"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "true")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", DEMO_CHAT_ID)
    monkeypatch.setenv("SMS_TEST_MODE", "true")
    monkeypatch.setenv("EMAIL_TEST_MODE", "true")
    monkeypatch.setenv("SMS_PROVIDER", "mock")
    monkeypatch.setenv("ALERT_SMS_RECIPIENTS", "+919182986020")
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


class FakeTelegramProvider:
    """Fake Telegram provider: returns canned results, records calls."""

    def __init__(self, results=None):
        self.results = list(results or [
            {"status": "sent", "provider": "telegram",
             "provider_msg_id": "42"}])
        self.calls = []

    def send(self, chat_id, text):
        self.calls.append((chat_id, text))
        if self.results:
            return self.results.pop(0)
        return {"status": "sent", "provider": "telegram",
                "provider_msg_id": "42"}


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


def _telegram_recipient(**over):
    r = {"telegram_chat_id": DEMO_CHAT_ID, "name": "Test Officer",
         "email": "", "consent": True, "verified": True,
         "opted_out": False}
    r.update(over)
    return r


# ---------------------------------------------------------------------------
# Config / env parsing
# ---------------------------------------------------------------------------

def test_test_mode_on_by_default_and_live_needs_token(monkeypatch):
    monkeypatch.delenv("TELEGRAM_TEST_MODE", raising=False)
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    assert is_test_mode() is True
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")
    assert is_test_mode() is True  # no token -> still test mode
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", FAKE_TOKEN)
    assert is_test_mode() is False
    assert telegram_configured() is True


def test_chat_ids_parsed_bad_entries_skipped(monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_IDS",
                       "123456789, not-a-chat, +919182986020, -100123, 123456789")
    # A phone number is not a chat id — it is skipped, never sent.
    assert get_telegram_chat_ids() == ["123456789", "-100123"]


def test_single_chat_id_helper(monkeypatch):
    assert get_single_telegram_chat_id() == (
        DEMO_CHAT_ID, "One Telegram chat configured.")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "")
    chat, note = get_single_telegram_chat_id()
    assert chat is None and "No Telegram chat id" in note


# ---------------------------------------------------------------------------
# Provider — HTTP layer (urlopen stubbed, never the real API)
# ---------------------------------------------------------------------------

class _FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_provider_send_success(monkeypatch):
    seen = {}

    def _fake_urlopen(req, timeout=30):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode())
        return _FakeResp({"ok": True, "result": {"message_id": 42}})

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    result = TelegramProvider(token=FAKE_TOKEN).send(DEMO_CHAT_ID, "hello")
    assert result["status"] == "sent"
    assert result["provider_msg_id"] == "42"
    # Token in the URL path (Bot API style), never in the body.
    assert FAKE_TOKEN in seen["url"]
    assert seen["body"] == {"chat_id": 123456789, "text": "hello"}
    # Plain text: no parse_mode, so a "*" in a name cannot break it.
    assert "parse_mode" not in seen["body"]


def test_provider_send_401_bad_token_plain_words(monkeypatch):
    def _fake_urlopen(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {},
            io.BytesIO(b'{"ok":false,"description":"Unauthorized"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    result = TelegramProvider(token="bad-token").send(DEMO_CHAT_ID, "hello")
    assert result["status"] == "failed"
    assert "401" in result["error"]
    assert "@BotFather" in result["error"]


def test_provider_send_403_not_started_plain_words(monkeypatch):
    def _fake_urlopen(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 403, "Forbidden", {},
            io.BytesIO(b'{"ok":false,"description":"Forbidden: bot was blocked"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)
    result = TelegramProvider(token=FAKE_TOKEN).send(DEMO_CHAT_ID, "hello")
    assert result["status"] == "failed"
    assert "403" in result["error"]
    assert "/start" in result["error"]


def test_provider_requires_token(monkeypatch):
    # An empty token falls back to the env token (same as the SMS
    # providers); with no token anywhere, construction fails fast.
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        TelegramProvider(token="")


def test_bad_chat_id_raises():
    with pytest.raises(ValueError, match="chat id"):
        TelegramProvider(token=FAKE_TOKEN).send("+919182986020", "hello")


# ---------------------------------------------------------------------------
# send_telegram — test mode, retries, missing token
# ---------------------------------------------------------------------------

def test_send_telegram_test_mode_logs_only_provider_never_called():
    provider = FakeTelegramProvider()
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=True,
                        outbox=InMemoryOutbox(), provider=provider,
                        config=SendingConfig(), sleep=lambda s: None)
    assert rec["status"] == "test-logged"
    assert rec["channel"] == "telegram"
    assert rec["cost_estimate"] == 0
    assert provider.calls == []


def test_send_telegram_live_retries_then_sends(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")
    provider = FakeTelegramProvider(results=[
        {"status": "failed", "provider": "telegram", "error": "boom 1"},
        {"status": "failed", "provider": "telegram", "error": "boom 2"},
        {"status": "sent", "provider": "telegram", "provider_msg_id": "7"},
    ])
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=False,
                        outbox=InMemoryOutbox(), provider=provider,
                        config=SendingConfig(), sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert rec["attempts"] == 3
    assert len(provider.calls) == 3


def test_send_telegram_live_all_failures_is_failed_record(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")
    provider = FakeTelegramProvider(results=[
        {"status": "failed", "provider": "telegram", "error": "down"}
        for _ in range(3)])
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=False,
                        outbox=InMemoryOutbox(), provider=provider,
                        config=SendingConfig(), sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert rec["attempts"] == 3
    assert "3 attempts" in rec["note"]


def test_send_telegram_live_missing_token_stays_in_test_mode(monkeypatch):
    # No token can never live-send: is_test_mode() stays True, so
    # the message is test-logged and nothing goes out.
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=False,
                        outbox=InMemoryOutbox(), config=SendingConfig(),
                        sleep=lambda s: None)
    assert rec["status"] == "test-logged"


def test_send_telegram_provider_failure_is_failed_record(monkeypatch):
    # A provider that fails at construction (e.g. bad config) is a
    # failed outbox record, never a raise — the alert still saves.
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")

    def _broken_provider():
        raise RuntimeError("Telegram not configured: missing TELEGRAM_BOT_TOKEN.")

    monkeypatch.setattr("telegram_provider.get_provider", _broken_provider)
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=False,
                        outbox=InMemoryOutbox(), config=SendingConfig(),
                        sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert "TELEGRAM_BOT_TOKEN" in rec["note"]


def test_send_telegram_paused_queues(monkeypatch):
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "false")
    provider = FakeTelegramProvider()
    rec = send_telegram(DEMO_CHAT_ID, "hello", alert_id=1, is_test=False,
                        outbox=InMemoryOutbox(), provider=provider,
                        config=SendingConfig(paused=True),
                        sleep=lambda s: None)
    assert rec["status"] == "queued"
    assert provider.calls == []


# ---------------------------------------------------------------------------
# send_alert_telegram — same text as the SMS template
# ---------------------------------------------------------------------------

def test_alert_telegram_same_text_as_sms_template():
    outbox = InMemoryOutbox()
    records = send_alert_telegram(
        _alert(), [_telegram_recipient()], "ALERT_URGENT",
        outbox=outbox, config=SendingConfig())
    assert len(records) == 1
    assert records[0]["channel"] == "telegram"
    assert records[0]["status"] == "test-logged"
    assert records[0]["recipient"] == "*****6789"
    assert "60 cases" in records[0]["body"]
    assert "TEST ALERT URGENT" in records[0]["body"]


def test_alert_telegram_opted_out_logged_not_sent():
    records = send_alert_telegram(
        _alert(), [_telegram_recipient(opted_out=True)], "ALERT_URGENT",
        outbox=InMemoryOutbox(), config=SendingConfig())
    assert records[0]["status"] == "failed"
    assert "opted out" in records[0]["note"]


def test_telegram_recipients_from_env_and_store():
    class Store:
        def list_recipients(self, state, district):
            return [{"name": "Officer", "telegram_chat_id": "987654321",
                     "consent": True, "verified": True, "opted_out": False},
                    {"name": "NoChat", "telegram_chat_id": "",
                     "consent": True, "verified": True, "opted_out": False}]

    recips = telegram_recipients_for_alert(_alert(), Store())
    assert {r["telegram_chat_id"] for r in recips} == {
        DEMO_CHAT_ID, "987654321"}


# ---------------------------------------------------------------------------
# notify_alert — Telegram is the default phone channel when configured
# ---------------------------------------------------------------------------

def test_urgent_alert_with_telegram_sends_telegram_not_sms():
    outbox = InMemoryOutbox()
    res = notify_alert(_alert(), user_store=FakeUserStore(),
                       outbox=outbox, config=SendingConfig())
    assert len(res["email"]) == 3
    assert len(res["telegram"]) == 1
    assert res["telegram"][0]["status"] == "test-logged"
    assert res["telegram"][0]["channel"] == "telegram"
    assert "60 cases" in res["telegram"][0]["body"]
    # Free channel chosen: no SMS at all (and no SMS cost).
    assert res["sms"] == []


def test_warning_alert_gets_email_only_no_telegram():
    res = notify_alert(_alert(level="Warning"), user_store=FakeUserStore(),
                       outbox=InMemoryOutbox(), config=SendingConfig())
    assert len(res["email"]) == 3
    assert res["telegram"] == []
    assert res["sms"] == []


def test_urgent_alert_without_token_falls_back_to_sms(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    res = notify_alert(_alert(), user_store=FakeUserStore(),
                       outbox=InMemoryOutbox(), config=SendingConfig())
    assert len(res["telegram"]) == 0
    assert len(res["sms"]) == 1
    assert res["sms"][0]["status"] == "test-logged"


def test_legacy_delivery_status_has_telegram_channel():
    notification = notify_alert(_alert(), user_store=FakeUserStore(),
                                outbox=InMemoryOutbox(),
                                config=SendingConfig())
    status = legacy_delivery_status(_alert(), notification)
    assert status["channels"]["telegram"]["status"] == "test-logged"
    assert status["channels"]["telegram"]["provider"] == "telegram"
    assert status["channels"]["sms"]["status"] == "not_configured"


# ---------------------------------------------------------------------------
# Bed alerts — Urgent bed report uses Telegram when configured
# ---------------------------------------------------------------------------

def test_bed_urgent_uses_telegram_when_configured():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from alerts_engine import InMemoryAlertStore
    from bed_reports import InMemoryBedStore, create_bed_reports_router

    store = InMemoryBedStore({("maharashtra", "pune"): 422})
    store.recipients.append(
        {"name": "Test Officer", "phone": "+919999999999",
         "email": "officer@example.in", "consent": True,
         "opted_out": False, "verified": True,
         "state_ut": "Maharashtra", "district_name": "Pune",
         "telegram_chat_id": DEMO_CHAT_ID})
    outbox = InMemoryOutbox()
    app = FastAPI()
    app.include_router(create_bed_reports_router(
        store, alert_store=InMemoryAlertStore(), outbox=outbox,
        caller_dep=lambda: {"role": "admin", "district": None,
                            "state": None, "username": "admin@test.local"}))
    r = TestClient(app).post("/api/v2/bed-reports", json={
        "hospital_name": "Test General Hospital", "district": "Pune",
        "state": "Maharashtra", "total_beds": 100, "free_beds": 4,
        "icu_free_beds": 1, "reported_at": "2026-12-26T09:00:00+00:00",
        "reported_by": "Duty officer", "is_test": True})
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["alert"]["level"] == "Urgent"
    assert data["notifications"]["telegram"] == 1
    assert data["notifications"]["sms"] == 0
    assert data["notifications"]["email"] == 1
    telegram_recs = [rec for rec in outbox.list()
                     if rec["channel"] == "telegram"]
    assert len(telegram_recs) == 1
    assert "4 free beds of 100" in telegram_recs[0]["body"]
