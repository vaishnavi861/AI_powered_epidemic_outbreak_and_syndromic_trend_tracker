"""SMS alerts for the epidemic tracker — Limits 3 (SMS) fix.

Standalone module: it does NOT import main.py, and main.py was NOT
edited for this. The integrator wires it in (see
``send_alert_notifications`` below and SMS-SETUP.md).

Two providers, one interface
-----------------------------
* ``MockSmsProvider`` (default) — test / demo mode. Records every
  message to ``build/backend/sms_outbox.json`` and NEVER sends
  anything. This is the safe default: with no credentials at all,
  an alert still produces a visible, checkable record.
* ``TwilioSmsProvider`` — real sending via Twilio. Reads
  ``TWILIO_ACCOUNT_SID``, ``TWILIO_AUTH_TOKEN`` and
  ``TWILIO_FROM_NUMBER`` from the environment / ``.env`` — never
  hard-coded, never in this file. Uses the ``twilio`` library when
  it is installed; otherwise a documented ``urllib`` HTTP client
  against the Twilio Messages REST API (same credentials, same
  endpoint, no extra dependency).
* ``GupshupSmsProvider`` — real sending via Gupshup (Indian,
  DLT-native). Reads ``GUPSHUP_USERID`` and ``GUPSHUP_PASSWORD``
  from the environment / ``.env``. One HTTPS GET to the
  Gupshup Enterprise SMS API, no extra dependency. See
  ``sms_provider.GupshupProvider`` for the DLT notes — the same
  rules apply here.

Switching providers
-------------------
Set ``SMS_PROVIDER=mock`` (default) or ``SMS_PROVIDER=twilio``
or ``SMS_PROVIDER=gupshup`` in ``.env``. Anything else raises
``ValueError`` at provider creation — silently falling back to
mock while the operator thinks a real provider is live would
hide a failure.

How POST /alerts/check should call it (for the integrator)
----------------------------------------------------------
In ``main.py:check_alert``, after ``saved`` is built (the alert
dict the endpoint already saves — state, disease, alert_date,
forecast_cases, threshold, reason), call::

    from sms import send_alert_notifications
    delivery = send_alert_notifications(
        alert=dict(saved),                      # or the AlertItem dict
        recipients=[...],                       # E.164 numbers, e.g. "+919XXXXXXXXX"
        is_test=False,                          # True for synthetic / ingested test weeks
    )

and attach ``delivery`` to the ``AlertCheckResponse`` (or return it
from a ``POST /alerts/notify`` endpoint). ``delivery`` is the alert
delivery-status object the dashboard reads::

    {
      "alert_id": 1,
      "is_test": False,
      "channels": {
        "dashboard": {"status": "sent",
                      "note": "Alert row saved; shown on the dashboard."},
        "email":     {"status": "not_configured",
                      "note": "Gmail is the connected mailbox; ..."},
        "sms":       {"status": "sent" | "not_configured" | "failed",
                      "provider": "mock" | "twilio",
                      "recipients": [ {delivery record}, ... ]},
      },
    }

Channel statuses are exactly ``sent`` / ``not_configured`` /
``failed`` so the dashboard can show "SMS: not configured"
honestly until Twilio credentials exist, instead of pretending
an SMS went out. ``mock`` deliveries report status ``sent`` with
provider ``mock`` and a ``mock_id`` — the dashboard must label
those "SMS (test mode — not really sent)".

Email path (documented here, NOT sent from this module)
-------------------------------------------------------
Gmail is the user's connected mailbox. An email alert is sent via
Gmail to the configured recipients (test target used so far:
the alert recipient address — do NOT send to it from the sandbox).
Subject starts ``"TEST ALERT — "`` when the data is synthetic /
ingested test data, otherwise ``"OUTBREAK ALERT — "``. The body
must state, in plain language, whether the cases are real
(EpiClim / IDSP data) or synthetic test data, and the week the
alert covers. This module never sends email; it only reports the
email channel as ``not_configured`` until the integrator wires
the Gmail send (see SMS-SETUP.md).

No real SMS is ever sent by importing this module or by running
its tests — the test block at the bottom runs in mock mode only.
"""

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

# ---------------------------------------------------------------------------
# Small .env loader (stdlib only — no python-dotenv dependency).
# Real deployments should set real environment variables; .env is a
# convenience for local dev on the student's laptop. Values already
# in the environment always win over .env.
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(os.path.abspath(__file__))
_OUTBOX_PATH = os.path.join(_HERE, "sms_outbox.json")
_ENV_PATH = os.path.join(_HERE, ".env")


def _load_dotenv(path=_ENV_PATH):
    """Load KEY=VALUE lines from a .env file into os.environ (no overwrite)."""
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key, value = key.strip(), value.strip().strip("'\"")
                # Expand ${OTHER_VAR} from values already in the
                # environment (e.g. DATABASE_URL built from
                # POSTGRES_PASSWORD, listed above it in .env).
                while "${" in value:
                    start = value.find("${")
                    end = value.find("}", start)
                    if end == -1:
                        break
                    var = value[start + 2:end]
                    value = value[:start] + os.environ.get(var, "") + value[end + 1:]
                if key and key not in os.environ:
                    os.environ[key] = value
    except FileNotFoundError:
        pass  # No .env file: environment variables (or defaults) apply.


_load_dotenv()

SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "mock").strip().lower()

# E.164: "+" then 8–15 digits. Twilio requires this format; the mock
# enforces it too so a bad number is caught in testing, not in prod.
_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _validate_to(to):
    if not isinstance(to, str) or not _E164_RE.match(to.strip()):
        raise ValueError(
            f"Bad phone number {to!r}: use E.164 format, e.g. +91 "
            "followed by the 10-digit mobile number "
            "(+country code, no spaces or dashes)."
        )
    return to.strip()


# ---------------------------------------------------------------------------
# Message text
# ---------------------------------------------------------------------------

def format_alert_sms(alert, is_test=False):
    """Format one alert as a short, plain-language SMS.

    ``alert`` is a dict with the fields ``POST /alerts/check``
    already saves (see models.AlertItem): ``state``, ``disease``,
    ``alert_date`` (week starting), ``forecast_cases`` (or
    ``cases``), ``threshold``, and optionally ``reason``.
    ``is_test=True`` (or ``alert.get("is_test")``) marks synthetic /
    ingested test data — the word TEST is then the first thing in
    the message, so nobody mistakes a drill for a real outbreak.

    Kept under ~300 characters (about 2 SMS segments) on purpose:
    long messages cost more and get skimmed in an emergency.
    """
    state = alert.get("state", "?")
    disease = alert.get("disease", "?")
    week = alert.get("alert_date") or alert.get("week") or "?"
    cases = alert.get("forecast_cases", alert.get("cases", "?"))
    threshold = alert.get("threshold", "?")
    reason = (alert.get("reason") or "").strip()
    test = bool(is_test or alert.get("is_test"))

    try:
        cases_txt = f"{float(cases):.0f}"
    except (TypeError, ValueError):
        cases_txt = str(cases)
    try:
        threshold_txt = f"{float(threshold):.0f}"
    except (TypeError, ValueError):
        threshold_txt = str(threshold)

    prefix = "TEST ALERT" if test else "OUTBREAK ALERT"
    body = (
        f"{prefix}: {disease} surge in {state}, week of {week}. "
        f"{cases_txt} cases expected, above the alert level of "
        f"{threshold_txt}. "
    )
    if test:
        body += "This is TEST data, not a real outbreak. "
    if reason:
        # One short reason only — the full reason lives on the dashboard.
        short_reason = reason if len(reason) <= 120 else reason[:117] + "..."
        body += short_reason + " "
    body += "Check the tracker dashboard for details."
    return body.strip()


# ---------------------------------------------------------------------------
# Providers
# ---------------------------------------------------------------------------

class MockSmsProvider:
    """Test/demo provider. Records messages, never sends anything.

    Every message is appended to ``sms_outbox.json`` next to this
    file, so a test run leaves a checkable record: who it would
    have gone to, the exact text, and when. Safe to run anywhere,
    including this sandbox.
    """

    name = "mock"

    def __init__(self, outbox_path=_OUTBOX_PATH):
        self.outbox_path = outbox_path

    def send(self, to, body):
        to = _validate_to(to)
        record = {
            "id": f"mock-{uuid.uuid4().hex[:12]}",
            "to": to,
            "body": body,
            "status": "sent",
            "provider": "mock",
            "message_id": None,  # real Twilio SIDs look like SMxxxx; mock has none
            "mock_id": None,
            "sent_at": _utc_now_iso(),
            "note": "Mock delivery — recorded only, no real SMS sent.",
        }
        record["mock_id"] = record["id"]
        self._append(record)
        return record

    def _append(self, record):
        try:
            with open(self.outbox_path, encoding="utf-8") as fh:
                outbox = json.load(fh)
            if not isinstance(outbox, list):
                outbox = []
        except (FileNotFoundError, json.JSONDecodeError):
            outbox = []
        outbox.append(record)
        with open(self.outbox_path, "w", encoding="utf-8") as fh:
            json.dump(outbox, fh, indent=2, ensure_ascii=False)


class TwilioSmsProvider:
    """Real provider via Twilio.

    Credentials come from the environment only:
    ``TWILIO_ACCOUNT_SID``, ``TWILIO_AUTH_TOKEN``,
    ``TWILIO_FROM_NUMBER`` (the Twilio number, E.164, e.g. the
    trial number Twilio assigns). Missing credentials raise
    ``RuntimeError`` with status ``not_configured`` — the caller
    turns that into the dashboard's "SMS: not configured" instead
    of crashing the alert check.

    Two sending paths, in order:
    1. The ``twilio`` library (``pip install twilio``) when
       importable — the supported path.
    2. A stdlib ``urllib`` POST to
       ``https://api.twilio.com/2010-04-01/Accounts/{SID}/Messages.json``
       with HTTP Basic auth (SID as username, token as password).
       Same API, same credentials, no extra install — used only
       when the library is missing, and the delivery record says
       which path was used (``via: "twilio-lib"`` / ``"twilio-http"``).
    """

    name = "twilio"

    def __init__(self, account_sid=None, auth_token=None, from_number=None):
        _load_dotenv()
        self.account_sid = account_sid or os.environ.get("TWILIO_ACCOUNT_SID")
        self.auth_token = auth_token or os.environ.get("TWILIO_AUTH_TOKEN")
        self.from_number = from_number or os.environ.get("TWILIO_FROM_NUMBER")
        missing = [k for k, v in {
            "TWILIO_ACCOUNT_SID": self.account_sid,
            "TWILIO_AUTH_TOKEN": self.auth_token,
            "TWILIO_FROM_NUMBER": self.from_number,
        }.items() if not v]
        if missing:
            raise RuntimeError(
                "Twilio is not configured: missing " + ", ".join(missing)
                + ". Set them in build/backend/.env (see .env.example "
                "and SMS-SETUP.md) or keep SMS_PROVIDER=mock. "
                "No SMS was sent."
            )
        if self.account_sid.startswith(("ACtest", "SKtest")):
            raise RuntimeError("Test credentials cannot send real SMS.")
        _validate_to(self.from_number)

    def send(self, to, body):
        to = _validate_to(to)
        try:
            from twilio.rest import Client  # type: ignore

            client = Client(self.account_sid, self.auth_token)
            msg = client.messages.create(body=body, from_=self.from_number, to=to)
            return {
                "id": msg.sid,
                "to": to,
                "body": body,
                "status": "sent",
                "provider": "twilio",
                "message_id": msg.sid,
                "mock_id": None,
                "sent_at": _utc_now_iso(),
                "via": "twilio-lib",
                "note": "Sent via Twilio (twilio library).",
            }
        except ImportError:
            return self._send_via_http(to, body)
        except Exception as exc:  # Twilio API error (bad number, trial limit, ...)
            err = str(exc)
            if "21608" in err:
                err += (" — Twilio error 21608: the recipient number is not "
                        "verified. On a trial account only the max 5 verified "
                        "numbers can receive SMS. Verify the number in the "
                        "Twilio Console and try again.")
            return {
                "id": None,
                "to": to,
                "body": body,
                "status": "failed",
                "provider": "twilio",
                "message_id": None,
                "mock_id": None,
                "sent_at": _utc_now_iso(),
                "via": "twilio-lib",
                "error": err,
                "note": "Twilio rejected the message — see error. "
                        "On a trial account this is usually an "
                        "unverified recipient (error 21608).",
            }

    def _send_via_http(self, to, body):
        """Fallback: raw HTTPS POST to the Twilio Messages API."""
        import base64

        url = (
            "https://api.twilio.com/2010-04-01/Accounts/"
            f"{self.account_sid}/Messages.json"
        )
        data = urllib.parse.urlencode(
            {"To": to, "From": self.from_number, "Body": body}
        ).encode()
        creds = base64.b64encode(
            f"{self.account_sid}:{self.auth_token}".encode()
        ).decode()
        req = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Authorization": f"Basic {creds}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.loads(resp.read())
            return {
                "id": payload.get("sid"),
                "to": to,
                "body": body,
                "status": "sent",
                "provider": "twilio",
                "message_id": payload.get("sid"),
                "mock_id": None,
                "sent_at": _utc_now_iso(),
                "via": "twilio-http",
                "note": "Sent via Twilio (stdlib urllib fallback — "
                        "the twilio library was not installed).",
            }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            err = f"HTTP {exc.code}: {detail[:300]}"
            if "21608" in err:
                err += (" — Twilio error 21608: the recipient number is not "
                        "verified (trial account: only verified numbers).")
            return {
                "id": None,
                "to": to,
                "body": body,
                "status": "failed",
                "provider": "twilio",
                "message_id": None,
                "mock_id": None,
                "sent_at": _utc_now_iso(),
                "via": "twilio-http",
                "error": err,
                "note": "Twilio rejected the message — see error.",
            }
        except Exception as exc:
            # Network failure (no route, DNS, timeout): a failed
            # record, never a raise.
            return {
                "id": None,
                "to": to,
                "body": body,
                "status": "failed",
                "provider": "twilio",
                "message_id": None,
                "mock_id": None,
                "sent_at": _utc_now_iso(),
                "via": "twilio-http",
                "error": f"Network error calling Twilio: {exc}",
                "note": "Twilio could not be reached — see error.",
            }


def get_provider(name=None):
    """Build the provider named by ``SMS_PROVIDER`` (default: mock).

    Raises ``ValueError`` for an unknown name and ``RuntimeError``
    when a real provider is asked for but not configured — both are
    meant to be caught by the caller and shown as
    "SMS: not configured" / "SMS: failed", never swallowed.
    """
    name = (name or SMS_PROVIDER).strip().lower()
    if name == "mock":
        return MockSmsProvider()
    if name == "twilio":
        return TwilioSmsProvider()
    if name == "gupshup":
        return GupshupSmsProvider()
    raise ValueError(
        f"Unknown SMS_PROVIDER {name!r}: use 'mock', 'twilio' or 'gupshup'."
    )


class GupshupSmsProvider:
    """Real provider via Gupshup (Indian, DLT-native).

    Credentials come from the environment only:
    ``GUPSHUP_USERID`` and ``GUPSHUP_PASSWORD``. Optional DLT
    values: ``GUPSHUP_PRINCIPAL_ENTITY_ID`` and the DLT template
    ids (``GUPSHUP_DLT_TEMPLATE_ID_WARNING`` / ``_URGENT``, or
    the MSG91 template ids). One HTTPS GET to
    ``enterprise.smsgupshup.com/GatewayAPI/rest`` — no SDK.
    Success is ``success | <message-id>``; ``error | 102 | ...``
    means bad user ID / password. Missing credentials raise
    ``RuntimeError`` (not configured). Network failures return a
    failed record, never a raise.
    """

    name = "gupshup"

    def __init__(self, userid=None, password=None, principal_entity_id=None):
        _load_dotenv()
        self.userid = userid or os.environ.get("GUPSHUP_USERID")
        self.password = password or os.environ.get("GUPSHUP_PASSWORD")
        self.principal_entity_id = (
            principal_entity_id or os.environ.get("GUPSHUP_PRINCIPAL_ENTITY_ID"))
        missing = [k for k, v in {
            "GUPSHUP_USERID": self.userid,
            "GUPSHUP_PASSWORD": self.password,
        }.items() if not v]
        if missing:
            raise RuntimeError(
                "Gupshup is not configured: missing " + ", ".join(missing)
                + ". Set them in build/backend/.env (see .env.example "
                "and SMS-SETUP.md) or keep SMS_PROVIDER=mock. "
                "No SMS was sent."
            )

    def send(self, to, body):
        to = _validate_to(to)
        params = {
            "method": "SendMessage",
            "send_to": to.replace("+", ""),
            "msg": body,
            "msg_type": "TEXT",
            "userid": self.userid,
            "auth_scheme": "plain",
            "password": self.password,
            "v": "1.1",
            "format": "text",
        }
        sender = os.environ.get("SMS_SENDER_ID")
        if sender:
            params["mask"] = sender
        if self.principal_entity_id:
            params["principalEntityId"] = self.principal_entity_id
        url = ("https://enterprise.smsgupshup.com/GatewayAPI/rest?"
               + urllib.parse.urlencode(params))
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode(errors="replace").strip()
            parts = [p.strip() for p in text.split("|")]
            if parts and parts[0].lower() == "success":
                return {
                    "id": parts[1] if len(parts) > 1 else None,
                    "to": to, "body": body, "status": "sent",
                    "provider": "gupshup",
                    "message_id": parts[1] if len(parts) > 1 else None,
                    "mock_id": None, "sent_at": _utc_now_iso(),
                    "note": "Sent via Gupshup.",
                }
            err = f"Gupshup rejected the message: {text[:300]}"
            if "102" in text:
                err += (" — Gupshup error 102: authentication failed. "
                        "Check GUPSHUP_USERID / GUPSHUP_PASSWORD.")
            return {
                "id": None, "to": to, "body": body, "status": "failed",
                "provider": "gupshup", "message_id": None, "mock_id": None,
                "sent_at": _utc_now_iso(), "error": err,
                "note": "Gupshup rejected the message — see error.",
            }
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")
            return {
                "id": None, "to": to, "body": body, "status": "failed",
                "provider": "gupshup", "message_id": None, "mock_id": None,
                "sent_at": _utc_now_iso(),
                "error": f"HTTP {exc.code}: {detail[:300]}",
                "note": "Gupshup rejected the message — see error.",
            }
        except Exception as exc:
            return {
                "id": None, "to": to, "body": body, "status": "failed",
                "provider": "gupshup", "message_id": None, "mock_id": None,
                "sent_at": _utc_now_iso(),
                "error": f"Network error calling Gupshup: {exc}",
                "note": "Gupshup could not be reached — see error.",
            }


def send_sms(to, body, provider=None):
    """Send one SMS. Returns a delivery record (never raises for a
    failed send — a failure is a record with status ``failed``).

    ``provider`` may be a provider instance or a name
    (``"mock"`` / ``"twilio"``); default is the ``SMS_PROVIDER``
    env var. A bad phone number raises ``ValueError`` (caller
    error, not a delivery failure). If the Twilio provider cannot
    even be built (credentials missing), the record has status
    ``not_configured`` instead of raising, so an alert check can
    still save the alert and report the SMS honestly.
    """
    try:
        prov = provider or get_provider()
        if isinstance(prov, str):
            prov = get_provider(prov)
        return prov.send(to, body)
    except RuntimeError as exc:  # Twilio not configured
        return {
            "id": None,
            "to": to,
            "body": body,
            "status": "not_configured",
            "provider": "twilio",
            "message_id": None,
            "mock_id": None,
            "sent_at": _utc_now_iso(),
            "error": str(exc),
            "note": "SMS not configured — no credentials. "
                    "See SMS-SETUP.md.",
        }


# ---------------------------------------------------------------------------
# Alert notifications + delivery-status object (what the integrator calls)
# ---------------------------------------------------------------------------

EMAIL_NOT_CONFIGURED_NOTE = (
    "Email alerts are not wired in yet. Gmail is the user's connected "
    "mailbox; an email alert would be sent via Gmail to the configured "
    "recipients, subject 'TEST ALERT — ...' for test/synthetic data "
    "and 'OUTBREAK ALERT — ...' for real data, and the body must state "
    "whether the cases are real or synthetic test data. No email is "
    "sent from this module or from the sandbox."
)


def build_delivery_status(alert, sms_results, email_status="not_configured",
                          email_note=None, is_test=False):
    """Build the alert delivery-status object for the dashboard/API.

    ``sms_results`` is a list of delivery records from ``send_sms``
    (or ``[]`` when there are no SMS recipients). Overall SMS
    status: ``sent`` if every record sent, ``failed`` if any
    failed, ``not_configured`` if any record says so (or no
    provider configured). The dashboard shows one line per
    channel from this — e.g. "SMS: not configured".
    """
    test = bool(is_test or (isinstance(alert, dict) and alert.get("is_test")))
    if not sms_results:
        sms_channel = {
            "status": "not_configured",
            "provider": SMS_PROVIDER,
            "recipients": [],
            "note": "No SMS recipients configured — set ALERT_SMS_RECIPIENTS "
                    "in .env (comma-separated E.164 numbers).",
        }
    else:
        statuses = {r.get("status") for r in sms_results}
        if statuses == {"sent"}:
            overall = "sent"
        elif "not_configured" in statuses:
            overall = "not_configured"
        else:
            overall = "failed"
        sms_channel = {
            "status": overall,
            "provider": sms_results[0].get("provider", SMS_PROVIDER),
            "recipients": sms_results,
            "note": ("Mock delivery — recorded only, no real SMS sent."
                     if sms_results[0].get("provider") == "mock" else
                     "Sent via Twilio." if overall == "sent" else
                     "One or more SMS deliveries failed — see recipients."),
        }
    return {
        "alert_id": alert.get("id") if isinstance(alert, dict) else None,
        "state": alert.get("state") if isinstance(alert, dict) else None,
        "disease": alert.get("disease") if isinstance(alert, dict) else None,
        "is_test": test,
        "channels": {
            "dashboard": {
                "status": "sent",
                "note": "Alert row saved; shown on the dashboard "
                        "(/alerts) as soon as the check runs.",
            },
            "email": {
                "status": email_status,
                "note": email_note or EMAIL_NOT_CONFIGURED_NOTE,
            },
            "sms": sms_channel,
        },
    }


def send_alert_notifications(alert, recipients=None, is_test=False,
                             provider=None, email_status="not_configured",
                             email_note=None):
    """Send an alert over SMS (and report email/dashboard honestly).

    This is the function ``POST /alerts/check`` should call after
    it saves an alert (see module docstring). It formats the SMS
    with :func:`format_alert_sms`, sends one copy per recipient,
    and returns the delivery-status object from
    :func:`build_delivery_status`. It never raises for a failed
    send — failures are records inside the returned object — so a
    broken SMS setup can never stop the alert itself being saved.
    ``recipients`` defaults to ``ALERT_SMS_RECIPIENTS`` in the
    environment (comma-separated E.164 numbers); an empty list
    means "SMS: not configured".
    """
    test = bool(is_test or (isinstance(alert, dict) and alert.get("is_test")))
    body = format_alert_sms(alert, is_test=test)
    if recipients is None:
        raw = os.environ.get("ALERT_SMS_RECIPIENTS", "")
        recipients = [r.strip() for r in raw.split(",") if r.strip()]
    results = []
    for to in recipients:
        try:
            results.append(send_sms(to, body, provider=provider))
        except ValueError as exc:  # bad number in the recipient list
            results.append({
                "id": None, "to": to, "body": body,
                "status": "failed", "provider": SMS_PROVIDER,
                "message_id": None, "mock_id": None,
                "sent_at": _utc_now_iso(),
                "error": str(exc),
                "note": "Bad recipient number — fix ALERT_SMS_RECIPIENTS.",
            })
    return build_delivery_status(alert, results, email_status=email_status,
                                 email_note=email_note, is_test=test)


# ---------------------------------------------------------------------------
# Standalone test (mock mode only — never sends a real SMS)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    test_alert = {
        "id": 1,
        "state": "Maharashtra",
        "disease": "Dengue",
        "alert_date": "2026-12-14",
        "forecast_cases": 180,
        "threshold": 20.0,
        "reason": "180 cases in the week of 2026-12-14, above the "
                  "threshold of 20.0 (2x the prior-4-week average of 10.0).",
        "is_test": True,
    }
    print("provider:", get_provider("mock").name)
    print("--- alert SMS ---")
    print(format_alert_sms(test_alert, is_test=True))
    # Placeholder recipient: mock records only, never dialled, never
    # sent. Put real officer numbers in ALERT_SMS_RECIPIENTS (.env)
    # — no real phone number belongs in this file.
    placeholder_to = "+910000000000"
    delivery = send_alert_notifications(
        test_alert,
        recipients=[placeholder_to],
        is_test=True,
        provider="mock",
    )
    print("--- delivery status ---")
    print(json.dumps(delivery, indent=2))
    print("--- plain test SMS ---")
    print(json.dumps(
        send_sms(placeholder_to,
                 "Test message from the epidemic tracker (mock mode — "
                 "no real SMS sent).", provider="mock"),
        indent=2))
    print("outbox:", _OUTBOX_PATH)
