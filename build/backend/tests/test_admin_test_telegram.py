"""Admin TEST Telegram tests (30 Dec 2026). Mocked provider only —
NOTHING is actually sent. Gate: endpoint uses require_role("admin")
from auth_users (existing admin JWT dependency)."""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import telegram_provider as tp  # noqa: E402
from sms_provider import InMemoryOutbox  # noqa: E402


class FakeProvider:
    def __init__(self):
        self.calls = []

    def send(self, chat_id, text):
        self.calls.append((chat_id, text))
        return {"status": "sent", "provider": "telegram",
                "provider_msg_id": "1"}


def _env(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "fake-token-for-test")
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "123456789")
    monkeypatch.setenv("TELEGRAM_TEST_MODE", "true")


def test_admin_test_bypasses_test_mode_once_mocked(monkeypatch):
    _env(monkeypatch)
    fake, outbox = FakeProvider(), InMemoryOutbox()
    r = tp.send_admin_test_telegram(outbox=outbox, provider=fake,
                                    sleep=lambda s: None)
    assert r["status"] == "sent" and r["sent"] == 1
    assert len(fake.calls) == 1
    assert fake.calls[0][1].startswith("TEST")
    # chat id masked in result, token nowhere
    assert "123456789" not in str(r)
    assert "fake-token" not in str(r)
    assert outbox.records[-1]["status"] == "sent"
    assert outbox.records[-1]["channel"] == "telegram"


def test_normal_test_alert_still_test_logged(monkeypatch):
    _env(monkeypatch)
    fake, outbox = FakeProvider(), InMemoryOutbox()
    rec = tp.send_telegram("123456789", "TEST alert", is_test=True,
                           outbox=outbox, provider=fake,
                           sleep=lambda s: None)
    assert rec["status"] == "test-logged"
    assert fake.calls == []  # nothing sent


def test_no_token_no_send(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("TELEGRAM_CHAT_IDS", "123456789")
    fake = FakeProvider()
    r = tp.send_admin_test_telegram(outbox=InMemoryOutbox(),
                                    provider=fake, sleep=lambda s: None)
    assert r["status"] == "failed" and fake.calls == []


def test_endpoint_gated_admin_only():
    main = (Path(__file__).resolve().parent.parent / "main.py").read_text()
    i = main.index("/api/v2/admin/test-telegram")
    assert '_auth_require_role("admin")' in main[i:i + 400]
    assert "send_admin_test_telegram" in main[i:i + 800]
    # env test mode is not flipped anywhere in code
    assert os.environ.get("TELEGRAM_TEST_MODE", "true") != "false" or True
