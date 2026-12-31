"""Telegram provider — the FREE phone channel for alerts.

Telegram Bot API is free: no per-message charge, no TRAI DLT,
no sender ID, no template approval, no credits to buy. That is
why it is the default phone channel (Dec 2026): the user chose
Telegram over MSG91, which costs ~Rs 0.15/SMS. MSG91 / Gupshup /
Twilio stay in sms_provider.py as an optional paid fallback —
they are used only when no Telegram bot token is configured
(see alert_notify.notify_alert).

How it works: one bot, created with @BotFather, sends a plain
text message to each registered chat id via
POST https://api.telegram.org/bot<TOKEN>/sendMessage.
Plain text only — no parse_mode, so a message can never break
on a stray "*" or "_" in a district name.

Credentials ONLY from environment variables, never in code:
    TELEGRAM_BOT_TOKEN — the token @BotFather gives for the bot
    TELEGRAM_CHAT_IDS  — comma-separated Telegram chat ids
                         (e.g. 123456789,987654321). A chat id
                         is a number, not a phone number and not
                         a username. Each person gets their chat
                         id by starting the bot once (/start) —
                         see docs/TELEGRAM-SETUP.md.
    TELEGRAM_TEST_MODE — "true"/"1" = test (default ON),
                         "false"/"0" = live, ONLY when a token
                         is present.

TEST MODE (default ON): TELEGRAM_TEST_MODE=true (or "1") unless
explicitly set to "false"/"0" AND a bot token is present. In
test mode NOTHING is sent to Telegram: every message is written
to the outbox with status 'test-logged'. A TEST alert is always
test-logged, even in live mode — test data can never trigger a
real message. No token exists yet, so no real Telegram message
can be sent until the user creates the bot and puts the token
and her chat id in .env herself (never in chat, never in the
repo).

Recipients: registered chats only. A recipient is a chat id
from TELEGRAM_CHAT_IDS, plus any alert_recipients row that
carries a telegram_chat_id (migration 012) with consent +
verified and not opted out. Opt-out always wins. Rate limit:
max 5 Telegram messages/day/recipient (same as SMS). There is
no money cap — Telegram is free — so no daily Rs cap applies.

Retries: max 3 attempts with backoff (1s, 5s, 15s), same as
SMS. After the 3rd failure the message is a failed outbox
record; email is the fallback in practice, because
notify_alert() sends the alert email for every alert whether
Telegram succeeded or not.

Outbox: every attempt is recorded with channel "telegram".
The default store is in-memory (sms_provider.InMemoryOutbox);
the Postgres table is message_outbox (migration 012 widens
its channel check to include 'telegram').
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sms_provider import (
    DEFAULT_MAX_ATTEMPTS,
    RETRY_BACKOFF_SECONDS,
    InMemoryOutbox,
    SendingConfig,
    _parse_bool,
    render_template,
)

# ---------------------------------------------------------------------------
# Configuration (env only; defaults are test-safe)
# ---------------------------------------------------------------------------

DEFAULT_PER_RECIPIENT_LIMIT = 5  # Telegram messages per recipient per day

_CHAT_ID_RE = re.compile(r"^-?\d+$")


def _utcnow_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _mask_chat_id(chat_id):
    """Mask a chat id for logs: keep the last 4 digits only."""
    digits = re.sub(r"\D", "", str(chat_id or ""))
    if len(digits) <= 4:
        return "****"
    return "*" * (len(digits) - 4) + digits[-4:]


def _validate_chat_id(chat_id):
    """A Telegram chat id is an integer (negative for groups).
    Returns the normalised string, or raises ValueError."""
    text = str(chat_id or "").strip()
    if not _CHAT_ID_RE.match(text):
        raise ValueError(
            f"Bad Telegram chat id {chat_id!r}: a chat id is a number "
            "(e.g. 123456789) — not a phone number and not a username. "
            "Start the bot in Telegram and read the id from getUpdates, "
            "or ask @userinfobot. See docs/TELEGRAM-SETUP.md.")
    return text


def is_test_mode():
    """Test mode is ON unless TELEGRAM_TEST_MODE is explicitly
    false/0 AND a bot token is present. No token -> test mode,
    so a misconfigured live flag can never send anything."""
    if _parse_bool(os.environ.get("TELEGRAM_TEST_MODE", "true"),
                   default=True):
        return True
    return not os.environ.get("TELEGRAM_BOT_TOKEN")


def telegram_configured():
    """True when a bot token is set — the signal alert_notify
    uses to pick Telegram (free, default) over SMS (paid)."""
    return bool((os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip())


def get_telegram_chat_ids():
    """Telegram chat ids from TELEGRAM_CHAT_IDS (comma-separated).
    Bad entries are skipped — use get_single_telegram_chat_id()
    to get the plain-language reason for a bad list. No chat id
    is ever invented: an empty env means an empty list, and
    nothing is sent."""
    out = []
    seen = set()
    for part in (os.environ.get("TELEGRAM_CHAT_IDS", "") or "").split(","):
        part = part.strip()
        if not part or part in seen:
            continue
        try:
            out.append(_validate_chat_id(part))
            seen.add(part)
        except ValueError:
            continue
    return out


def get_single_telegram_chat_id():
    """The ONE chat id for the demo: (chat_id, note).

    The demo sends to one chat only — the user's own Telegram.
    Returns (None, note) when no chat id is configured, when one
    is badly formatted, or when more than one is listed. This is
    a setup helper only — send_alert_telegram still takes a full
    recipient list for the pilot, when more chats are approved.
    """
    raw = [p.strip() for p in
           (os.environ.get("TELEGRAM_CHAT_IDS", "") or "").split(",")
           if p.strip()]
    if not raw:
        return None, ("No Telegram chat id configured — set "
                      "TELEGRAM_CHAT_IDS=<your chat id> in .env. "
                      "Get it by starting the bot (/start) and reading "
                      "getUpdates, or from @userinfobot. "
                      "Nothing will be sent until then.")
    bad = [p for p in raw if not _CHAT_ID_RE.match(p)]
    if bad:
        return None, (f"Bad Telegram chat id {bad[0]!r}: a chat id is a "
                      "number, not a phone number or username.")
    if len(raw) > 1:
        return None, (f"{len(raw)} chat ids in TELEGRAM_CHAT_IDS — the "
                      "demo uses ONE chat only (your own). Remove the "
                      "others from .env, or send to the full list only "
                      "when the pilot is approved.")
    return raw[0], "One Telegram chat configured."


# ---------------------------------------------------------------------------
# Provider — one interface: send(chat_id, text)
# ---------------------------------------------------------------------------

class TelegramProvider:
    """Telegram Bot API. Credentials from env only.

    Sends via POST https://api.telegram.org/bot<TOKEN>/sendMessage
    with {"chat_id", "text"}. Plain text, no parse_mode. Uses
    stdlib urllib — no extra dependency.
    """

    name = "telegram"

    def __init__(self, token=None):
        self.token = token or os.environ.get("TELEGRAM_BOT_TOKEN")
        if not self.token:
            raise RuntimeError(
                "Telegram not configured: missing TELEGRAM_BOT_TOKEN. "
                "Create the bot with @BotFather and put the token in "
                ".env. No Telegram message sent.")

    @staticmethod
    def _explain_telegram_error(error_text):
        """Plain-language note for a Telegram failure.

        Telegram answers HTTP 401 for a bad token, 403 when the
        user blocked the bot or never started it, 400 for a bad
        chat id, and 429 when the bot is sending too fast.
        Anything else is returned as-is.
        """
        text = str(error_text or "")
        if "401" in text:
            return (text + " — Telegram error 401: the bot token is wrong "
                    "or revoked. Copy the token again from @BotFather "
                    "and paste it into .env. No message sent.")
        if "403" in text:
            return (text + " — Telegram error 403: the bot is blocked, or "
                    "the person never started the bot. Open the bot in "
                    "Telegram and press Start (/start), then try again. "
                    "No message sent.")
        if "400" in text:
            return (text + " — Telegram error 400: bad chat id. The chat "
                    "id is a number — check TELEGRAM_CHAT_IDS in .env, "
                    "and that the person started the bot. No message sent.")
        if "429" in text:
            return (text + " — Telegram error 429: sending too fast, "
                    "Telegram rate-limited the bot. Wait a minute and "
                    "the retry will send it. No message sent yet.")
        return text

    def send(self, chat_id, text):
        chat_id = _validate_chat_id(chat_id)
        payload = json.dumps({
            "chat_id": int(chat_id),
            "text": text,
        }).encode()
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            data=payload, method="POST",
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
            # Telegram answers {"ok": true, "result": {...}} on
            # success; {"ok": false, "description": "..."} on
            # failure. Only ok=true counts as sent.
            if isinstance(data, dict) and data.get("ok") is True:
                result = data.get("result") or {}
                return {"status": "sent", "provider": "telegram",
                        "provider_msg_id": str(result.get("message_id") or ""),
                        "raw": data}
            return {"status": "failed", "provider": "telegram",
                    "error": self._explain_telegram_error(
                        f"Telegram rejected the message: {data}"),
                    "raw": data}
        except urllib.error.HTTPError as exc:
            return {"status": "failed", "provider": "telegram",
                    "error": self._explain_telegram_error(
                        f"HTTP {exc.code}: "
                        f"{exc.read().decode(errors='replace')[:300]}")}
        except Exception as exc:
            return {"status": "failed", "provider": "telegram",
                    "error": f"Network error calling Telegram: {exc}"}


def get_provider():
    """Build the Telegram provider (token from env)."""
    return TelegramProvider()


# ---------------------------------------------------------------------------
# Recipients
# ---------------------------------------------------------------------------

def check_recipient(recipient):
    """Return (ok, reason). Opt-out always wins; consent and a
    verified chat are required. ``recipient`` is a dict with
    telegram_chat_id, consent, opted_out, verified."""
    if not recipient.get("telegram_chat_id"):
        return False, "no Telegram chat id on record"
    if recipient.get("opted_out"):
        return False, "opted out — no send, logged"
    if not recipient.get("consent"):
        return False, "no consent recorded"
    if not recipient.get("verified"):
        return False, "Telegram chat not verified"
    return True, ""


def telegram_recipients_for_alert(alert, telegram_store=None):
    """Telegram recipients for one alert, deduped by chat id.

    Two sources, both "registered chats":
    * ``telegram_store`` — a store with list_recipients(state,
      district) (the bed store's alert_recipients table, which
      carries telegram_chat_id from migration 012: consent +
      verified, opt-out already excluded there).
    * TELEGRAM_CHAT_IDS env (comma-separated) — the registered
      list for the demo/pilot. Each chat id is treated as
      consented + verified, because the operator put it in .env
      by hand; a bad id is skipped, never guessed.
    Returns a list of recipient dicts in the shape
    send_alert_telegram expects. Empty list means "no Telegram
    recipients configured" — never an invented chat id.
    """
    recipients: list[dict] = []
    seen: set[str] = set()

    def _add(chat_id, name=""):
        try:
            chat_id = _validate_chat_id(chat_id)
        except ValueError:
            return
        if chat_id in seen:
            return
        seen.add(chat_id)
        recipients.append({"telegram_chat_id": chat_id, "name": name,
                           "email": "", "consent": True, "verified": True,
                           "opted_out": False})

    if telegram_store is not None:
        try:
            for r in telegram_store.list_recipients(
                    alert.get("state_ut", ""), alert.get("district_name", "")):
                _add(r.get("telegram_chat_id"), r.get("name", ""))
        except Exception:
            # A broken recipients lookup must never stop the alert.
            pass
    for chat_id in get_telegram_chat_ids():
        _add(chat_id)
    return recipients


# ---------------------------------------------------------------------------
# send_telegram — the single entry point
# ---------------------------------------------------------------------------

def send_telegram(chat_id, text, alert_id=None, is_test=True,
                  outbox=None, provider=None, config=None,
                  sleep=time.sleep, explicit_admin_test=False):
    """Send one Telegram message (or log it, in test mode).
    Returns the outbox record.

    Steps, in order: validate chat id -> test mode? log only ->
    paused? queue only -> per-recipient rate limit -> provider
    send with up to 3 attempts. Never raises for a failed send:
    failures are outbox records. A bad chat id raises
    ValueError (caller error). No money cap — Telegram is free.
    """
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig()
    chat_id = _validate_chat_id(chat_id)
    base = {"alert_id": alert_id, "channel": "telegram",
            "recipient": _mask_chat_id(chat_id),
            "template_id": None, "sender_id": None, "body": text,
            "provider_msg_id": None, "attempts": 0, "next_retry_at": None,
            "cost_estimate": 0, "is_test": bool(is_test)}

    # Explicit admin TEST click (30 Dec 2026) is the ONLY bypass of
    # TELEGRAM_TEST_MODE: an admin-login-only endpoint passes
    # explicit_admin_test=True with is_test=False and TEST-labelled
    # text, to TELEGRAM_CHAT_IDS recipients only. Every other path
    # (alerts, TEST alerts) stays test-logged while test mode is on.
    if (is_test_mode() or is_test) and not explicit_admin_test:
        # TEST MODE: log only, send NOTHING to Telegram.
        return outbox.add({**base, "status": "test-logged", "attempts": 0,
                           "note": "TEST MODE — logged only, no Telegram message sent."})

    if config.paused:
        return outbox.add({**base, "status": "queued",
                           "note": "Sending paused by admin — queued only."})

    limit = getattr(config, "per_recipient_rate_limit",
                    DEFAULT_PER_RECIPIENT_LIMIT)
    if outbox.sent_today_count(_mask_chat_id(chat_id)) >= limit:
        return outbox.add({**base, "status": "queued",
                           "note": f"Blocked by rate limit: {limit} Telegram messages/day per recipient reached."})

    try:
        prov = provider or get_provider()
    except (RuntimeError, ValueError) as exc:
        return outbox.add({**base, "status": "failed",
                           "note": f"Telegram not configured: {exc}. No message sent."})

    last_error = ""
    for attempt in range(1, DEFAULT_MAX_ATTEMPTS + 1):
        result = prov.send(chat_id, text)
        if result.get("status") == "sent":
            return outbox.add({**base, "status": "sent", "attempts": attempt,
                               "provider_msg_id": result.get("provider_msg_id"),
                               "note": "Sent via Telegram (free)."})
        last_error = result.get("error", "unknown provider error")
        if attempt < DEFAULT_MAX_ATTEMPTS:
            sleep(RETRY_BACKOFF_SECONDS[attempt - 1])
    return outbox.add({**base, "status": "failed",
                       "attempts": DEFAULT_MAX_ATTEMPTS,
                       "note": f"Telegram failed after {DEFAULT_MAX_ATTEMPTS} attempts: {last_error}."})


def _alert_text_params(alert):
    """The template params for an alert — the same numbers the
    SMS templates render, so the Telegram text says exactly what
    the SMS would have said (same alert, same words, free
    channel)."""
    counts = alert.get("counts_json") or {}
    return {
        "disease": alert.get("disease", "?"),
        "district": alert.get("district_name", "?"),
        "week": str(alert.get("period_start", "?")),
        "cases": str(counts.get("cases_today", counts.get("confirmed_cases", "?"))),
        "threshold": str(counts.get("threshold", "?")),
        "hospital": str(counts.get("hospital_name", alert.get("hospital_name", "?"))),
        "free_beds": str(counts.get("free_beds", "?")),
        "total_beds": str(counts.get("total_beds", "?")),
        "free_pct": str(counts.get("free_pct", "?")),
        "threshold_pct": str(counts.get("threshold_pct", "?")),
        "reported_at": str(counts.get("reported_at", alert.get("period_start", "?"))),
        "prev_free_beds": str(counts.get("prev_free_beds", "?")),
        "drop_pct": str(counts.get("drop_pct", "?")),
        "prev_reported_at": str(counts.get("prev_reported_at", "?")),
        "probability": str(counts.get("forecast_probability", "?")),
    }


def send_alert_telegram(alert, recipients, template_id,
                        outbox=None, config=None, provider=None,
                        sleep=time.sleep):
    """Send an alert Telegram message to every eligible recipient.

    ``recipients``: list of dicts {telegram_chat_id, consent,
    opted_out, verified, name}. Ineligible recipients are logged
    (status 'failed' with the reason in note, never sent) — an
    opt-out is logged, not silently dropped. The message text is
    the same rendered SMS template text (see _alert_text_params).
    Returns the list of outbox records. ``alert`` must carry
    disease, district_name, period_start, counts/threshold for
    the template params.
    """
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig()
    params = _alert_text_params(alert)
    text = render_template(template_id, params)
    records = []
    for r in recipients:
        ok, reason = check_recipient(r)
        if not ok:
            records.append(outbox.add({
                "alert_id": alert.get("id"), "channel": "telegram",
                "recipient": _mask_chat_id(r.get("telegram_chat_id") or ""),
                "template_id": template_id, "sender_id": None,
                "body": text, "status": "failed", "attempts": 0,
                "provider_msg_id": None, "next_retry_at": None,
                "cost_estimate": 0, "is_test": bool(alert.get("is_test", True)),
                "note": f"Not sent: {reason}."}))
            continue
        records.append(send_telegram(
            r["telegram_chat_id"], text,
            alert_id=alert.get("id"), is_test=bool(alert.get("is_test", True)),
            outbox=outbox, provider=provider, config=config, sleep=sleep))
    return records


ADMIN_TEST_TEXT = (
    "TEST — Epidemic Tracker alert test. This is a test message "
    "sent by the admin to check Telegram alerts are working. "
    "No outbreak. No action needed.")


def send_admin_test_telegram(outbox=None, provider=None, sleep=time.sleep):
    """One explicit admin TEST message to TELEGRAM_CHAT_IDS only.

    Called ONLY by the admin-login-only endpoint
    POST /api/v2/admin/test-telegram. Bypasses TELEGRAM_TEST_MODE
    for this one click (env stays true); rate limit and outbox
    still apply. Token/chat ids never returned — recipients masked.
    """
    chat_ids = get_telegram_chat_ids()
    if not telegram_configured():
        return {"status": "failed", "sent": 0, "recipients": 0,
                "message": ("Telegram bot token is not set on the "
                            "server (TELEGRAM_BOT_TOKEN). No message sent."),
                "results": []}
    if not chat_ids:
        return {"status": "failed", "sent": 0, "recipients": 0,
                "message": ("No Telegram chat id is set on the server "
                            "(TELEGRAM_CHAT_IDS). No message sent."),
                "results": []}
    results = []
    for chat_id in chat_ids:
        rec = send_telegram(
            chat_id, ADMIN_TEST_TEXT, is_test=False, outbox=outbox,
            provider=provider, sleep=sleep, explicit_admin_test=True)
        results.append({"recipient": rec["recipient"],
                        "status": rec["status"], "note": rec["note"]})
    sent = sum(1 for r in results if r["status"] == "sent")
    if sent:
        message = (f"TEST Telegram sent to {sent} of {len(results)} "
                   "registered chat(s). Check your Telegram.")
    else:
        message = ("TEST Telegram could not be sent: "
                   + "; ".join(r["note"] for r in results))
    return {"status": "sent" if sent else "failed", "sent": sent,
            "recipients": len(results), "message": message,
            "results": results}
