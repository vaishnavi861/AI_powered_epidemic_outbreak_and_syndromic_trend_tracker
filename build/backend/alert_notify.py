"""Shared alert notification dispatcher — the ONE place that
sends mail + a phone message for an alert.

Phone channel (Dec 2026): **Telegram, free, is the default**
— Telegram Bot API costs nothing, needs no TRAI DLT, no
sender ID and no credits. SMS (MSG91 / Gupshup / Twilio in
sms_provider.py) is kept as an optional paid fallback and is
used only when no Telegram bot token is configured. See
docs/TELEGRAM-SETUP.md. No real Telegram message or SMS has
been sent from this build.

Before this module, every alert path notified differently:
* bed reports (bed_reports.py) — mail + SMS, wired.
* legacy POST /alerts/check (main.py) — SMS only in mock mode
  via the old sms.py, email "not wired" (not_configured).
* forecast check POST /alerts/v2/check-forecast (main.py) —
  alerts were created and returned, and NOTHING was notified.
* clinic reports (clinic.py) — reports were stored and
  published on SSE, and NO alert was ever evaluated or notified.
* IDSP confirmed rows — evaluate_idsp_trigger() existed in
  alerts_engine.py but no code path ever called it.
* escalation POST /alerts/v2/escalation-check (alerts_api.py) —
  wrote a fake outbox record marked test-logged by hand,
  even for real alerts in live mode.

Every path now calls :func:`notify_alert` (or
:func:`raise_idsp_alert` for IDSP rows). The shared gate,
applied identically to all of them:

* Email: every health-authority user — admin, state_officer,
  district_officer, clinic_staff — from the users table at
  send time, plus the ALERT_EMAIL_TO admin copy. viewer never
  gets mail; inactive accounts and opted-out users do not.
  One outbox record per recipient (sent / failed /
  test-logged), masked addresses in logs.
* Phone (Telegram, default; SMS, paid fallback): Urgent alerts
  only (Warning/Watch get email only — a phone message for
  every Watch would spam officers). Telegram goes only to
  registered chats: the alert_recipients table for the alert's
  state/district (consent + verified, opt-out wins, migration
  012 adds telegram_chat_id) PLUS the TELEGRAM_CHAT_IDS env
  list, which is the registered list for the demo/pilot. When
  no Telegram bot token is set, the same Urgent-only gate
  falls back to SMS: only to registered recipients (the
  alert_recipients table + the ALERT_SMS_RECIPIENTS env list),
  DLT template-exact body, retries (3x), Rs 500/day cap, 5
  SMS/day per recipient, admin pause. Telegram has no money
  cap (it is free); it keeps the 5 messages/day per recipient
  limit and the 3x retries.
* Test mode (default): everything is test-logged, nothing is
  sent — a TEST alert is always test-logged, even in live
  mode, by design. A broken mail/phone setup never stops the
  alert itself being saved: failures are outbox records.
* Email IS the phone fallback in practice: the email is sent
  for every alert whether Telegram/SMS succeeded or not, so a failed
  phone message never means the alert went nowhere. (No separate
  email_fallback callback is passed to send_alert_sms here —
  that would send the same email twice, once as the fallback
  and once as the alert email.)
* Paused (SendingConfig.paused): nothing is sent or logged,
  exactly like the bed path — the caller reports the pause.

Forecast alerts have their own templates
(ALERT_FORECAST_URGENT / ALERT_FORECAST_WARNING in
sms_provider.py): a forecast alert has a probability, not a
case count, so the case template ("? cases") would be a lie.
Bed alerts keep their bed templates; clinic / IDSP / legacy
alerts use the case templates. The Telegram message text is
the same rendered template text the SMS would have carried —
same alert, same words, free channel.

This module never sends a real message in test mode and never
reads credentials itself — the providers do that, from env
only. No real email or SMS has been sent from this build.
"""

from __future__ import annotations

import os

from email_provider import send_alert_email_to_health_authorities
from sms_provider import (
    InMemoryOutbox,
    SendingConfig,
    bed_template_id_for,
    forecast_template_id_for,
    get_alert_sms_recipients,
    send_alert_sms,
    template_id_for,
)
from telegram_provider import (
    send_alert_telegram,
    telegram_configured,
    telegram_recipients_for_alert,
)

# Phone message goes out for Urgent alerts only. Warning and
# Watch get email (and the dashboard) — see the module docstring.
# Telegram is the default phone channel; SMS is the paid fallback
# when no Telegram bot token is configured.
SMS_LEVELS = ("Urgent",)
TELEGRAM_LEVELS = ("Urgent",)


def sms_recipients_for_alert(alert, sms_store=None):
    """SMS recipients for one alert, deduped by phone.

    Two sources, both "registered staff":
    * ``sms_store`` — a store with list_recipients(state,
      district) (the bed store's alert_recipients table:
      consent + verified, opt-out already excluded there).
    * ALERT_SMS_RECIPIENTS env (comma-separated E.164) — the
      registered list for the demo/pilot. Each number is
      treated as consented + verified, because the operator
      put it in .env by hand; a bad number is skipped, never
      guessed.
    Returns a list of recipient dicts in the shape
    send_alert_sms expects. Empty list means "no SMS
    recipients configured" — never an invented number.
    """
    recipients: list[dict] = []
    seen: set[str] = set()

    def _add(phone, name=""):
        phone = str(phone or "").strip()
        if not phone or phone in seen:
            return
        seen.add(phone)
        recipients.append({"phone": phone, "name": name, "email": "",
                           "consent": True, "verified": True,
                           "opted_out": False})

    if sms_store is not None:
        try:
            for r in sms_store.list_recipients(
                    alert.get("state_ut", ""), alert.get("district_name", "")):
                _add(r.get("phone"), r.get("name", ""))
        except Exception:
            # A broken recipients lookup must never stop the alert.
            pass
    for phone in get_alert_sms_recipients():
        _add(phone)
    return recipients


def _channel_status(records, test_logged_ok=True):
    """One channel status from its outbox records.

    "sent" when every record sent, "test-logged" when every
    record was test-logged (test mode / TEST alert),
    "failed" when any record failed, "not_configured" when
    there are no records at all (e.g. no recipients, or SMS
    skipped because the level is not Urgent).
    """
    if not records:
        return "not_configured"
    statuses = {r.get("status") for r in records}
    if statuses == {"sent"}:
        return "sent"
    if statuses == {"test-logged"}:
        return "test-logged"
    if "failed" in statuses:
        return "failed"
    if "sent" in statuses:
        return "sent"
    return next(iter(statuses))


def _template_id_for_alert(alert):
    """The message template for one alert: forecast alerts use
    the probability templates, bed alerts the bed templates,
    everything else the case templates."""
    if alert.get("source") == "forecast" or (
            alert.get("counts_json") or {}).get("forecast_probability") is not None:
        return forecast_template_id_for(alert["level"])
    if alert.get("disease") == "Beds":
        return bed_template_id_for(alert["level"])
    return template_id_for(alert["level"])


def notify_alert(alert, user_store=None, sms_store=None, outbox=None,
                 config=None, sleep=None):
    """Notify mail + phone for one alert dict (alerts_v2 shape).

    ``alert`` needs: id, district_name, state_ut, disease,
    period_start, level, plain_reason, counts_json, data_dates,
    source, is_test. Returns {"paused", "sms", "telegram",
    "email", "email_summary", "note"} where "sms"/"telegram"/
    "email" are the per-recipient outbox record lists. Phone:
    Urgent only — Telegram when a bot token is configured
    (free, default), SMS otherwise (paid fallback). Never
    raises for a failed send — failures are outbox records.
    A paused config returns no records at all.
    """
    outbox = outbox or InMemoryOutbox()
    config = config or SendingConfig.from_env()
    alert = dict(alert)
    if config.paused:
        return {"paused": True, "sms": [], "telegram": [],
                "email": [],
                "email_summary": {"recipient_count": 0,
                                  "recipients_masked": [], "skipped": []},
                "note": "Sending paused by admin — nothing sent or logged."}
    sleep_kw = {} if sleep is None else {"sleep": sleep}

    sms_records = []
    telegram_records = []
    if alert.get("level") in SMS_LEVELS:
        template_id = _template_id_for_alert(alert)
        if telegram_configured():
            # Free phone channel (default): Telegram instead of
            # SMS, so an Urgent alert costs nothing to send.
            telegram_records = send_alert_telegram(
                alert,
                telegram_recipients_for_alert(alert, sms_store),
                template_id, outbox=outbox, config=config, **sleep_kw)
        else:
            # Paid fallback, only when no Telegram bot exists.
            sms_records = send_alert_sms(
                alert, sms_recipients_for_alert(alert, sms_store),
                template_id, outbox=outbox, config=config, **sleep_kw)

    email_records, summary = send_alert_email_to_health_authorities(
        alert, user_store=user_store, outbox=outbox, **sleep_kw)
    note = (f"TEST MODE — logged only, nothing sent."
            if alert.get("is_test") else
            "Logged to the outbox (test mode unless live sending "
            "is configured).")
    return {"paused": False, "sms": sms_records,
            "telegram": telegram_records, "email": email_records,
            "email_summary": summary, "note": note}


def legacy_delivery_status(alert, notification):
    """The legacy POST /alerts/check delivery-status object
    (dashboard / email / sms channels), built from a
    notify_alert() result instead of the old sms.py mock-only
    path. Shape is the same as build_delivery_status in
    sms.py, so the dashboard reads it unchanged — except the
    email channel is now a real status (sent / test-logged /
    failed) instead of always "not_configured", and SMS goes
    through the real provider (MSG91 / Gupshup / Twilio /
    mock) instead of mock-only."""
    sms_records = notification.get("sms") or []
    telegram_records = notification.get("telegram") or []
    email_records = notification.get("email") or []
    sms_status = _channel_status(sms_records)
    telegram_status = _channel_status(telegram_records)
    email_status = _channel_status(email_records)
    return {
        "alert_id": alert.get("id"),
        "state": alert.get("state_ut") or alert.get("state"),
        "disease": alert.get("disease"),
        "is_test": bool(alert.get("is_test")),
        "channels": {
            "dashboard": {"status": "sent",
                          "note": "Alert row saved; shown on the dashboard."},
            "email": {"status": email_status,
                      "recipients": email_records,
                      "note": (notification.get("note") or "")
                              + (f" {len(email_records)} email recipient(s)."
                                 if email_records else
                                 " No email recipients configured.")},
            "telegram": {"status": telegram_status,
                         "provider": "telegram",
                         "recipients": telegram_records,
                         "note": (notification.get("note") or "")
                                 + ("" if telegram_records else
                                    " No Telegram sent: level is not Urgent, "
                                    "or no Telegram bot / chat ids configured.")},
            "sms": {"status": sms_status,
                    "provider": os.environ.get("SMS_PROVIDER", "msg91"),
                    "recipients": sms_records,
                    "note": (notification.get("note") or "")
                            + ("" if sms_records else
                               " No SMS sent: level is not Urgent, no SMS "
                               "recipients configured, or the phone alert "
                               "went via Telegram (free) instead.")},
        },
    }


def raise_idsp_alert(store, confirmed_cases, report_date, district_id,
                     district_name, state_ut, disease="Dengue",
                     today=None, user_store=None, sms_store=None,
                     outbox=None, config=None, sleep=None):
    """Raise (and notify) an alert for one confirmed IDSP row.

    evaluate_idsp_trigger() existed in alerts_engine.py but no
    code path ever called it — IDSP rows were listed in
    Outbreaks and never alerted. This is that path: the age
    rule caps an old report at Watch (never Urgent), the alert
    is upserted (one open alert per district + disease +
    period), and notify_alert() mails + phones it — but only
    when it is NEWLY created; a repeat row updates the open
    alert without re-notifying. Returns
    (alert, created, notification-or-None)."""
    from alerts_engine import evaluate_idsp_trigger, upsert_alert

    ev = evaluate_idsp_trigger(confirmed_cases, report_date, today=today)
    if ev["level"] is None:
        return None, False, None
    period = str(report_date)
    alert, created = upsert_alert(
        store, district_id, district_name, state_ut, disease,
        period, period, ev["level"], ev["reason"], ev["counts"],
        period, "idsp", is_test=False, actor="idsp")
    notification = None
    if created:
        notification = notify_alert(
            alert, user_store=user_store, sms_store=sms_store,
            outbox=outbox, config=config, sleep=sleep)
    return alert, created, notification
