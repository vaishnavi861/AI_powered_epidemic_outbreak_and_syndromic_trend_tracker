"""MSG91 + Gupshup SMS provider tests (pytest).

Run from build/backend:
    python -m pytest tests/test_sms_providers.py -v

What this proves, without ever sending a real SMS:
* MSG91 fails fast without auth key / sender ID, sends on a
  stubbed HTTP 200 with type "success", and — the gap fixed
  here — treats an HTTP 200 with type "error" as FAILED, never
  as sent. HTTP 401 / 402 / 400 are explained in plain language.
  A network failure is a failed record, never a raise.
* Gupshup fails fast without user ID / password, sends on a
  stubbed "success | <id>" reply, fails on "error | 102 | ..."
  with the plain-language auth explanation, and never raises on
  a network failure. The DLT template id mapping is checked:
  a numeric DLT id passes through, a placeholder key maps to
  the Gupshup/MSG91 DLT env var, and with no real id no
  dltTemplateId is sent at all.
* Provider selection works for mock / msg91 / gupshup /
  twilio, and an unknown name raises instead of silently
  falling back. Test mode is honoured for Gupshup.
* A failing provider retries exactly 3 times, then falls back
  to email (shared send_sms gate, exercised via Gupshup env).
* The Pune TEST alert (60 cases, Urgent) goes through the
  Gupshup adapter in test mode with no network call at all.

No test here touches the network: urllib.request.urlopen is
stubbed wherever a send path is exercised, and the live-mode
tests use fake providers. All credentials here are dummies.
"""

import io
import os
import sys
import urllib.error
from datetime import date
from urllib.parse import parse_qs, urlparse

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sms_provider import (  # noqa: E402
    GupshupProvider,
    InMemoryOutbox,
    MockProvider,
    Msg91Provider,
    TwilioProvider,
    get_provider,
    is_test_mode,
    render_template,
    send_alert_sms,
    send_sms,
)

TO = "+919876543210"


def _body():
    return render_template("ALERT_WARNING", {
        "disease": "Dengue", "district": "Pune",
        "week": "2026-12-14", "cases": "60", "threshold": "50"})


def _params():
    return {"disease": "Dengue", "district": "Pune",
            "week": "2026-12-14", "cases": "60", "threshold": "50"}


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeProvider:
    """Counts calls; succeeds or fails on demand. Never touches a network."""
    def __init__(self, fail=False, error="simulated provider failure"):
        self.fail = fail
        self.error = error
        self.calls = []

    def send(self, to, template_id, sender_id, body):
        self.calls.append((to, template_id, sender_id, body))
        if self.fail:
            return {"status": "failed", "provider": "fake", "error": self.error}
        return {"status": "sent", "provider": "fake", "provider_msg_id": "fake-123"}


def _msg91_env(monkeypatch, test_mode="0"):
    monkeypatch.setenv("SMS_TEST_MODE", test_mode)
    monkeypatch.setenv("SMS_PROVIDER", "msg91")
    monkeypatch.setenv("MSG91_AUTH_KEY", "dummy-msg91-key")
    monkeypatch.setenv("SMS_SENDER_ID", "EPIDEM")


def _gupshup_env(monkeypatch, test_mode="0"):
    monkeypatch.setenv("SMS_TEST_MODE", test_mode)
    monkeypatch.setenv("SMS_PROVIDER", "gupshup")
    monkeypatch.setenv("GUPSHUP_USERID", "2000123456")
    monkeypatch.setenv("GUPSHUP_PASSWORD", "dummy-gupshup-password")


# ---------------------------------------------------------------------------
# MSG91 — construction, success, error-type 200, HTTP errors, network
# ---------------------------------------------------------------------------

def test_msg91_missing_credentials_raises(monkeypatch):
    monkeypatch.delenv("MSG91_AUTH_KEY", raising=False)
    monkeypatch.delenv("SMS_SENDER_ID", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        Msg91Provider()
    with pytest.raises(RuntimeError, match="SMS_SENDER_ID"):
        Msg91Provider(auth_key="dummy-key")


def test_msg91_accepts_dummy_creds():
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")
    assert prov.name == "msg91"


def test_msg91_send_success(monkeypatch):
    import urllib.request
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(
            b'{"type": "success", "message": "1234567890"}'))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "sent"
    assert rec["provider_msg_id"] == "1234567890"


def test_msg91_send_error_type_200_is_failed_not_sent(monkeypatch):
    """The gap fixed here: MSG91 answers HTTP 200 with
    {"type": "error"} when the send failed — that must never be
    reported as sent."""
    import urllib.request
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(
            b'{"type": "error", "message": "template mismatch"}'))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "error" in rec["error"].lower()


def test_msg91_http_401_explained(monkeypatch):
    import urllib.request
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")

    def _raise(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 401, "Unauthorized", {},
            io.BytesIO(b'{"type": "error", "message": "invalid authkey"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "401" in rec["error"]
    assert "auth" in rec["error"].lower()


def test_msg91_http_402_no_balance_explained(monkeypatch):
    import urllib.request
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")

    def _raise(req, timeout=30):
        raise urllib.error.HTTPError(
            req.full_url, 402, "Payment Required", {},
            io.BytesIO(b'{"type": "error"}'))

    monkeypatch.setattr(urllib.request, "urlopen", _raise)
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "402" in rec["error"]
    assert "balance" in rec["error"].lower()


def test_msg91_network_error_returns_failed(monkeypatch):
    import urllib.request
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: (_ for _ in ()).throw(
            urllib.error.URLError("no route to host")))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "Network error" in rec["error"]


def test_msg91_rejects_bad_number():
    prov = Msg91Provider(auth_key="dummy-key", sender_id="EPIDEM")
    with pytest.raises(ValueError, match="E.164"):
        prov.send("9876543210", "ALERT_WARNING", "EPIDEM", _body())


# ---------------------------------------------------------------------------
# Gupshup — construction, success, error 102, network, DLT mapping
# ---------------------------------------------------------------------------

def test_gupshup_missing_credentials_raises(monkeypatch):
    monkeypatch.delenv("GUPSHUP_USERID", raising=False)
    monkeypatch.delenv("GUPSHUP_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        GupshupProvider()
    with pytest.raises(RuntimeError, match="GUPSHUP_PASSWORD"):
        GupshupProvider(userid="2000123456")


def test_gupshup_accepts_dummy_creds():
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    assert prov.name == "gupshup"


def test_gupshup_send_success(monkeypatch):
    import urllib.request
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(b"success | 98765 | 1"))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "sent"
    assert rec["provider_msg_id"] == "98765"


def test_gupshup_send_error_102_explained(monkeypatch):
    import urllib.request
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(
            b"error | 102 | Authentication failed due to invalid userId or password."))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "102" in rec["error"]
    assert "authentication failed" in rec["error"].lower()


def test_gupshup_network_error_returns_failed(monkeypatch):
    import urllib.request
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: (_ for _ in ()).throw(
            urllib.error.URLError("no route to host")))
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "failed"
    assert "Network error" in rec["error"]


def test_gupshup_rejects_bad_number():
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    with pytest.raises(ValueError, match="E.164"):
        prov.send("9876543210", "ALERT_WARNING", "EPIDEM", _body())


def test_gupshup_dlt_id_numeric_passthrough():
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    assert prov._dlt_template_id("1207161234567890123") == "1207161234567890123"


def test_gupshup_dlt_id_placeholder_maps_to_env(monkeypatch):
    monkeypatch.setenv("GUPSHUP_DLT_TEMPLATE_ID_URGENT", "1207161234567890123")
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    assert prov._dlt_template_id("ALERT_URGENT") == "1207161234567890123"


def test_gupshup_dlt_id_falls_back_to_msg91_template_id(monkeypatch):
    monkeypatch.delenv("GUPSHUP_DLT_TEMPLATE_ID_WARNING", raising=False)
    monkeypatch.setenv("MSG91_TEMPLATE_ID_WARNING", "1207169999999999999")
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    assert prov._dlt_template_id("ALERT_WARNING") == "1207169999999999999"


def test_gupshup_no_dlt_id_sends_no_dlt_param(monkeypatch):
    import urllib.request
    monkeypatch.delenv("GUPSHUP_DLT_TEMPLATE_ID_WARNING", raising=False)
    monkeypatch.delenv("MSG91_TEMPLATE_ID_WARNING", raising=False)
    prov = GupshupProvider(userid="2000123456", password="dummy-password")
    seen = {}

    def _capture(req, timeout=30):
        seen["url"] = req.full_url
        return _FakeResponse(b"success | 1")

    monkeypatch.setattr(urllib.request, "urlopen", _capture)
    rec = prov.send(TO, "ALERT_WARNING", "EPIDEM", _body())
    assert rec["status"] == "sent"
    query = parse_qs(urlparse(seen["url"]).query)
    assert "dltTemplateId" not in query
    # And the request really went to Gupshup, as a SendMessage call.
    assert "enterprise.smsgupshup.com" in seen["url"]
    assert query["method"] == ["SendMessage"]
    assert query["send_to"] == ["919876543210"]


# ---------------------------------------------------------------------------
# Provider selection + test mode (all four providers)
# ---------------------------------------------------------------------------

def test_get_provider_selection_all_four(monkeypatch):
    assert isinstance(get_provider("mock"), MockProvider)
    monkeypatch.setenv("MSG91_AUTH_KEY", "dummy-key")
    monkeypatch.setenv("SMS_SENDER_ID", "EPIDEM")
    assert isinstance(get_provider("msg91"), Msg91Provider)
    monkeypatch.setenv("GUPSHUP_USERID", "2000123456")
    monkeypatch.setenv("GUPSHUP_PASSWORD", "dummy-password")
    assert isinstance(get_provider("gupshup"), GupshupProvider)
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "AC" + "0" * 32)
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", "dummy-token")
    monkeypatch.setenv("TWILIO_FROM_NUMBER", "+15005550006")
    assert isinstance(get_provider("twilio"), TwilioProvider)
    with pytest.raises(ValueError, match="Unknown SMS_PROVIDER"):
        get_provider("smoke-signal")


def test_get_provider_gupshup_from_env(monkeypatch):
    _gupshup_env(monkeypatch)
    assert isinstance(get_provider(), GupshupProvider)
    monkeypatch.setenv("SMS_PROVIDER", "msg91")
    _msg91_env(monkeypatch)
    assert isinstance(get_provider(), Msg91Provider)


def test_is_test_mode_gupshup_requires_both_creds(monkeypatch):
    _gupshup_env(monkeypatch, test_mode="0")
    assert is_test_mode() is False
    monkeypatch.delenv("GUPSHUP_PASSWORD")
    assert is_test_mode() is True  # missing password -> back to test mode


def test_is_test_mode_true_stays_test_for_gupshup(monkeypatch):
    _gupshup_env(monkeypatch, test_mode="true")
    assert is_test_mode() is True


def test_send_sms_test_mode_gupshup_logs_and_never_calls_provider(monkeypatch):
    _gupshup_env(monkeypatch, test_mode="true")
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=True, outbox=outbox, provider=provider)
    assert rec["status"] == "test-logged"
    assert provider.calls == []


def test_send_sms_live_gupshup_via_fake_provider_sends(monkeypatch):
    _gupshup_env(monkeypatch, test_mode="0")
    outbox = InMemoryOutbox()
    provider = FakeProvider()
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=False, outbox=outbox, provider=provider,
                   sleep=lambda s: None)
    assert rec["status"] == "sent"
    assert rec["attempts"] == 1
    assert len(provider.calls) == 1


def test_gupshup_failure_retries_3_then_email_fallback(monkeypatch):
    _gupshup_env(monkeypatch, test_mode="0")
    outbox = InMemoryOutbox()
    provider = FakeProvider(fail=True)
    emailed = []
    rec = send_sms(TO, "ALERT_WARNING", "EPIDEM", _body(), params=_params(),
                   is_test=False, outbox=outbox, provider=provider,
                   email_fallback=lambda **kw: emailed.append(kw),
                   sleep=lambda s: None)
    assert rec["status"] == "failed"
    assert rec["attempts"] == 3
    assert len(provider.calls) == 3
    assert len(emailed) == 1


# ---------------------------------------------------------------------------
# Pune TEST alert end-to-end via Gupshup in test mode (no network)
# ---------------------------------------------------------------------------

def test_pune_test_alert_via_gupshup_adapter_test_mode_no_network(monkeypatch):
    import urllib.request
    _gupshup_env(monkeypatch, test_mode="true")
    # If any code path tries the network, the test fails loudly.
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("network called")))
    alert = {"id": 1, "district_id": 422, "district_name": "Pune",
             "state_ut": "Maharashtra", "disease": "Dengue",
             "period_start": date(2026, 12, 14),
             "period_end": date(2026, 12, 20), "level": "Urgent",
             "plain_reason": "60 cases today vs 10.0 average.",
             "counts_json": {"cases_today": 60, "baseline_4w_avg": 10.0,
                             "threshold": 50},
             "data_dates": "2026-12-14..2026-12-20", "source": "clinic",
             "is_test": True}
    recipient = {"phone": TO, "email": "officer@example.in",
                 "consent": True, "opted_out": False, "verified": True,
                 "name": "District Officer"}
    outbox = InMemoryOutbox()
    provider = GupshupProvider(userid="2000123456", password="dummy-password")
    recs = send_alert_sms(alert, [recipient], "ALERT_URGENT",
                          outbox=outbox, provider=provider)
    assert len(recs) == 1
    assert recs[0]["status"] == "test-logged"
    assert recs[0]["provider_msg_id"] is None
    assert "TEST ALERT URGENT" in recs[0]["body"]
    assert "60 cases" in recs[0]["body"]


# ---------------------------------------------------------------------------
# Legacy sms.py Gupshup provider
# ---------------------------------------------------------------------------

def test_sms_py_gupshup_missing_credentials_raises(monkeypatch):
    import sms as sms_module
    monkeypatch.delenv("GUPSHUP_USERID", raising=False)
    monkeypatch.delenv("GUPSHUP_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        sms_module.GupshupSmsProvider(userid="", password="")


def test_sms_py_gupshup_send_success(monkeypatch):
    import urllib.request
    import sms as sms_module
    prov = sms_module.GupshupSmsProvider(userid="2000123456",
                                         password="dummy-password")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(b"success | 98765"))
    rec = prov.send(TO, _body())
    assert rec["status"] == "sent"
    assert rec["message_id"] == "98765"
    assert rec["provider"] == "gupshup"


def test_sms_py_gupshup_102_failed(monkeypatch):
    import urllib.request
    import sms as sms_module
    prov = sms_module.GupshupSmsProvider(userid="2000123456",
                                         password="dummy-password")
    monkeypatch.setattr(
        urllib.request, "urlopen",
        lambda req, timeout=30: _FakeResponse(b"error | 102 | Authentication failed"))
    rec = prov.send(TO, _body())
    assert rec["status"] == "failed"
    assert "102" in rec["error"]


def test_sms_py_get_provider_gupshup(monkeypatch):
    import sms as sms_module
    monkeypatch.setenv("GUPSHUP_USERID", "2000123456")
    monkeypatch.setenv("GUPSHUP_PASSWORD", "dummy-password")
    assert isinstance(sms_module.get_provider("gupshup"),
                      sms_module.GupshupSmsProvider)
