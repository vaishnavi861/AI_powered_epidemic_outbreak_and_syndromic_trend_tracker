"""Stage 4 — email provider (TEST MODE by default).

Same outbox pattern as sms_provider.py: every email is recorded
in the outbox first, and in test mode NOTHING is sent — the
message is logged with status 'test-logged'.

Live sending is SMTP only, credentials from environment only:
    SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD,
    SMTP_FROM (or ALERT_EMAIL_FROM — same thing, the address
    alerts come from), SMTP_USE_TLS (default true).
    Alert recipients — WHO gets the email (Dec 2026 change):
    EVERY user with a health-authority role gets alert emails,
    not just one address. Recipients are computed at SEND time
    from the Postgres users table (see
    resolve_health_authority_email_recipients): role in
    HEALTH_AUTHORITY_EMAIL_ROLES (admin, state_officer,
    district_officer, clinic_staff — "hospital" in the user's
    words is clinic_staff), account active, not opted out of
    alert emails (users.email_opt_out, migration 011). viewer
    never gets alert emails. ALERT_EMAIL_TO / ALERT_EMAIL_RECIPIENTS
    is now only an EXTRA admin copy, added on top of the users —
    it is no longer the only recipient. When no user store is
    passed (tests, the setup check), the env addresses are used
    on their own, exactly as before, so old behaviour is kept
    for callers that have no database.
    A new health-authority user is a recipient from the next
    alert onwards — no .env edit, no list to maintain. A role
    change to viewer, a deactivation, or an opt-out stops the
    emails from the next alert onwards, the same way.
    Full addresses are never written to logs: only the count and
    masked addresses (see mask_email).
EMAIL_TEST_MODE=true (default) means test mode; live only when
explicitly false/"0" AND SMTP credentials are present.

Retries: a live SMTP send is tried up to 3 times (backoff 1s,
5s), like the SMS provider; after the 3rd failure the record
says so in plain language (see _explain_smtp_error) and the
caller keeps the alert — a broken mail setup can never stop
an alert being saved.

The SMS provider falls back to this module when SMS fails after
3 attempts (see sms_provider.send_sms, email_fallback callback).
Use make_email_fallback(alert, recipients, outbox) to build that
callback — it sends the real formatted alert email, not the
SMS text.
"""

from __future__ import annotations

import os
import re
import smtplib
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.message import EmailMessage

# Demo default recipient: the user's own alert address. Used only
# when ALERT_EMAIL_TO / ALERT_EMAIL_RECIPIENTS is unset. This is
# the address already recorded as her alert address in
# docs/NEEDS_FROM_ME.md; it is NOT a secret and it is NOT a
# sending switch — test mode (default) still logs only, and live
# sending needs SMTP credentials + EMAIL_TEST_MODE=false.
DEFAULT_ALERT_EMAIL_TO = "vaishnavia229@gmail.com"

MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = (1, 5)


def _utcnow_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _parse_bool(value, default=True):
    """Parse a true/false env value (true/false, 1/0, yes/no,
    on/off). Unknown text -> default, so a typo can never
    silently switch live sending on."""
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    return default


def _smtp_from():
    """The address alert mail comes from: ALERT_EMAIL_FROM first,
    then SMTP_FROM, then the SMTP login. Both names are accepted
    so .env only needs the one the user remembers."""
    return (os.environ.get("ALERT_EMAIL_FROM") or "").strip() \
        or (os.environ.get("SMTP_FROM") or "").strip()


def _health_authority_roles():
    """The roles that get alert emails, from auth_users (the
    module that owns roles). Falls back to the literal list if
    auth_users cannot be imported, so this module stays usable
    in tests that stub it out."""
    try:
        from auth_users import HEALTH_AUTHORITY_ROLES
        return tuple(HEALTH_AUTHORITY_ROLES)
    except Exception:  # noqa: BLE001 - fallback is the documented list
        return ("admin", "state_officer", "district_officer", "clinic_staff")


# The roles that get alert emails. "hospital" in the user's
# words is clinic_staff (hospital/clinic staff) — there is no
# separate "hospital" role. viewer never gets alert emails.
HEALTH_AUTHORITY_EMAIL_ROLES = _health_authority_roles()

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_valid_email(address):
    return bool(address) and bool(_EMAIL_RE.match(str(address).strip()))


def mask_email(address):
    """Mask an email for logs: vaishnavia229@gmail.com ->
    v***@gmail.com. Only the count and masked addresses are
    ever logged — never a full address list."""
    address = str(address or "").strip()
    if "@" not in address:
        return "***"
    local, domain = address.rsplit("@", 1)
    return (local[:1] + "***@" + domain) if local else "***@" + domain


def _user_dict(user):
    """A user as a plain dict, whether it came from a store's
    list_users(), list_health_authority_emails(), or a User
    object (to_public_dict)."""
    if isinstance(user, dict):
        return user
    if hasattr(user, "to_public_dict"):
        return user.to_public_dict()
    return {"email": getattr(user, "email", ""),
            "role": getattr(user, "role", ""),
            "active": getattr(user, "active", True),
            "email_opt_out": getattr(user, "email_opt_out", False)}


def resolve_health_authority_email_recipients(users, extra_emails=None):
    """Who gets alert emails, from a list of users — pure
    function, no database, no environment.

    A user qualifies when: role is a health-authority role
    (admin, state_officer, district_officer, clinic_staff),
    the account is active, they have not opted out of alert
    emails (email_opt_out), and the email address is valid.
    viewer is excluded, inactive accounts are excluded, opted-out
    users are excluded, bad/missing addresses are excluded.

    Returns (recipients, skipped): recipients is the deduped
    list of lowercase addresses (users first, in the order
    given, then extra_emails — the ALERT_EMAIL_TO admin copy —
    deduped against them); skipped is a list of
    {email, role, reason} so the caller can say WHO did not get
    the mail and why, without logging full addresses.
    Joining with a health-authority role is the opt-in: there is
    no separate consent flag for email. SMS/phone contact still
    needs consent — see sms_provider.check_recipient."""
    roles = _health_authority_roles()
    recipients: list[str] = []
    seen: set[str] = set()
    skipped: list[dict] = []

    def _add(address):
        address = str(address or "").strip().lower()
        if _is_valid_email(address) and address not in seen:
            seen.add(address)
            recipients.append(address)
            return True
        return False

    for raw in (users or []):
        user = _user_dict(raw)
        email = str(user.get("email") or "").strip().lower()
        role = str(user.get("role") or "")
        if role not in roles:
            skipped.append({"email": mask_email(email) or "(no email)",
                            "role": role,
                            "reason": "viewer — not a health-authority role"})
            continue
        if user.get("active") is False:
            skipped.append({"email": mask_email(email), "role": role,
                            "reason": "inactive account"})
            continue
        if user.get("email_opt_out"):
            skipped.append({"email": mask_email(email), "role": role,
                            "reason": "opted out of alert emails"})
            continue
        if not _is_valid_email(email):
            skipped.append({"email": "(no email on file)", "role": role,
                            "reason": "no valid email address"})
            continue
        _add(email)
    for extra in (extra_emails or []):
        _add(extra)
    return recipients, skipped


def _env_extra_emails():
    """ALERT_EMAIL_TO / ALERT_EMAIL_RECIPIENTS from the
    environment — now only an EXTRA admin copy, not the only
    recipient. Empty when unset (the demo default is applied
    by get_alert_email_recipients when there is no user store)."""
    raw = (os.environ.get("ALERT_EMAIL_TO") or "").strip() \
        or (os.environ.get("ALERT_EMAIL_RECIPIENTS") or "").strip()
    return [r.strip() for r in raw.split(",") if r.strip()]


def get_alert_email_recipients(user_store=None):
    """Alert email recipients.

    With a user store (the live path): every health-authority
    user in the users table (role, active, not opted out),
    PLUS the ALERT_EMAIL_TO env addresses as an extra admin
    copy, deduped. If the users table is empty, the env
    addresses (or the demo default, the user's own address)
    are used on their own, so an alert is never silently
    dropped to zero recipients.
    Without a user store (tests, the setup check): the env
    addresses on their own, or the demo default when unset —
    exactly the old behaviour. Test mode still blocks any send,
    so the default alone can never send a real email."""
    env_emails = _env_extra_emails()
    if user_store is None:
        return env_emails or [DEFAULT_ALERT_EMAIL_TO]
    try:
        if hasattr(user_store, "list_health_authority_emails"):
            users = user_store.list_health_authority_emails()
            recipients, _skipped = resolve_health_authority_email_recipients(
                users, extra_emails=env_emails)
        elif hasattr(user_store, "list_users"):
            recipients, _skipped = resolve_health_authority_email_recipients(
                user_store.list_users(), extra_emails=env_emails)
        else:
            recipients = env_emails
    except Exception:
        # A broken users lookup must never stop the alert: fall
        # back to the env addresses (or the demo default).
        recipients = env_emails
    return recipients or env_emails or [DEFAULT_ALERT_EMAIL_TO]


def validate_smtp_config():
    """Fail-fast check for live email sending. Returns
    (ok, missing, note): ok is True only when every value a live
    send needs is present. A missing value is named in plain
    language — the caller shows the note instead of attempting
    a send that would fail. Test mode does not need this check:
    nothing is sent there whatever is missing."""
    missing = []
    if not (os.environ.get("SMTP_HOST") or "").strip():
        missing.append("SMTP_HOST (e.g. smtp.gmail.com)")
    if not (os.environ.get("SMTP_USER") or "").strip():
        missing.append("SMTP_USER (your Gmail address)")
    if not (os.environ.get("SMTP_PASSWORD") or "").strip():
        missing.append("SMTP_PASSWORD (a Gmail App Password, NOT your normal password — "
                       "see docs/EMAIL-SETUP.md)")
    if missing:
        return False, missing, (
            "Email not configured: missing " + ", ".join(missing) +
            ". Put them in .env (never in chat) and try again. No email sent.")
    return True, [], "SMTP configured: host, user and password are all set."


def smtp_config_status():
    """One dict describing the email setup, for the setup check
    (scripts/check_env.py) and the Admin screen. Never includes
    a password or any part of one."""
    ok, missing, note = validate_smtp_config()
    return {"test_mode": is_test_mode(), "configured": ok,
            "missing": missing, "note": note,
            "from": _smtp_from() or "(defaults to SMTP_USER)",
            "recipients": get_alert_email_recipients(),
            "recipient_count": len(get_alert_email_recipients()),
            "recipient_source": ("ALERT_EMAIL_TO env (extra admin copy) "
                                 "+ users table at send time — every "
                                 "health-authority user gets alert emails; "
                                 "see docs/EMAIL-SETUP.md")}


def is_test_mode():
    if _parse_bool(os.environ.get("EMAIL_TEST_MODE", "true"), default=True):
        return True
    return not (os.environ.get("SMTP_HOST") and os.environ.get("SMTP_USER")
                and os.environ.get("SMTP_PASSWORD"))


@dataclass
class InMemoryEmailOutbox:
    records: list = field(default_factory=list)

    def add(self, record):
        record = dict(record)
        record.setdefault("id", f"out-{uuid.uuid4().hex[:12]}")
        record.setdefault("created_at", _utcnow_iso())
        self.records.append(record)
        return dict(record)

    def list(self, alert_id=None, status=None):
        out = list(self.records)
        if alert_id is not None:
            out = [r for r in out if r.get("alert_id") == alert_id]
        if status is not None:
            out = [r for r in out if r.get("status") == status]
        return [dict(r) for r in out]


def format_alert_email(alert, is_test=True):
    """Subject + body for an alert email. TEST is the first word
    of the subject for test/synthetic data, so nobody mistakes a
    drill for a real outbreak."""
    disease = alert.get("disease", "?")
    district = alert.get("district_name", "?")
    state = alert.get("state_ut", "?")
    level = alert.get("level", "?")
    week = str(alert.get("period_start", "?"))
    counts = alert.get("counts_json") or {}
    reason = alert.get("plain_reason", "")
    test = bool(is_test or alert.get("is_test"))
    prefix = "TEST ALERT" if test else "OUTBREAK ALERT"
    if disease == "Beds" and counts.get("hospital_name"):
        # Bed alert: hospital + bed numbers in the subject, so the
        # shortage is visible without opening the mail.
        subject = (f"{prefix} — {level}: Beds at {counts['hospital_name']}, "
                   f"{district}, {state} "
                   f"({counts.get('free_beds', '?')} free of "
                   f"{counts.get('total_beds', '?')}, reported {week})")
    else:
        subject = f"{prefix} — {level}: {disease} in {district}, {state} (week of {week})"
    lines = [
        subject,
        "",
        reason,
        "",
        f"Level: {level}",
        f"District: {district}, {state}",
        f"Disease: {disease}",
        f"Week: {week}",
        f"Counts: {counts}",
        f"Data dates: {alert.get('data_dates') or '?'}",
        f"Source: {alert.get('source') or '?'}",
        "",
        "This is TEST data, not a real outbreak." if test
        else "This is based on reported data. Verify with the district surveillance officer before acting.",
        "",
        "Act: open the tracker dashboard, acknowledge the alert, and follow the district response plan.",
    ]
    return subject, "\n".join(lines)


def _explain_smtp_error(exc):
    """Plain-language note for an SMTP failure, so the operator
    knows what to fix instead of seeing a bare SMTP code.

    The errors a Gmail setup actually hits: 535 (wrong App
    Password, or 2-Step Verification off, or the normal account
    password used instead of an App Password), 534 (needs a
    browser sign-in / app access), 550/553 (recipient rejected),
    connection refused / timeout / DNS (wrong host or port, or
    no internet), STARTTLS failure. Anything else is returned
    as-is.
    """
    text = str(exc)
    code = getattr(exc, "smtp_code", None)
    if code == 535 or "535" in text:
        return (text + " — SMTP error 535: Gmail refused the login. "
                "The SMTP_PASSWORD is wrong, or it is your normal Gmail "
                "password instead of a 16-character App Password. Turn on "
                "2-Step Verification, create a new App Password for Mail "
                "(Google Account > Security > App passwords), paste it "
                "into .env as SMTP_PASSWORD, and try again. No email sent.")
    if code == 534 or "534" in text:
        return (text + " — SMTP error 534: Gmail wants a browser sign-in "
                "first. Sign in to that Gmail account in a browser, then "
                "create the App Password there (see docs/EMAIL-SETUP.md). "
                "No email sent.")
    if code in (550, 553) or "550" in text or "553" in text:
        return (text + " — SMTP error: Gmail rejected the recipient "
                "address. Check ALERT_EMAIL_TO is a real address, "
                "spelled correctly. No email sent.")
    lowered = text.lower()
    if "connection refused" in lowered or "timed out" in lowered \
            or "name or service not known" in lowered \
            or "temporary failure in name resolution" in lowered \
            or "network is unreachable" in lowered:
        return (text + " — Could not reach the mail server. Check "
                "SMTP_HOST (smtp.gmail.com) and SMTP_PORT (587), and "
                "that this machine has internet. No email sent.")
    if "starttls" in lowered or "tls" in lowered:
        return (text + " — The secure (TLS) connection to the mail "
                "server failed. Check SMTP_USE_TLS=true and SMTP_PORT=587 "
                "for Gmail. No email sent.")
    return text


def send_email(to, subject, body, alert_id=None, is_test=True,
               outbox=None, smtp_config=None, sleep=time.sleep):
    """Send one email, or log it in test mode. Returns the outbox
    record. Never raises for a failed send — failures are records.
    A missing/invalid address raises ValueError (caller error).

    Live sends are tried up to 3 times (backoff 1s, 5s), like SMS.
    ``attempts`` in the record is the number of SMTP tries.
    ``sleep`` is injectable so tests never wait.
    """
    if not to or "@" not in str(to):
        raise ValueError(f"Bad email address {to!r}.")
    outbox = outbox or InMemoryEmailOutbox()
    base = {"alert_id": alert_id, "channel": "email", "recipient": to,
            "template_id": None, "sender_id": _smtp_from(),
            "body": body, "subject": subject, "provider_msg_id": None,
            "attempts": 0, "next_retry_at": None, "cost_estimate": 0,
            "is_test": bool(is_test)}
    cfg = smtp_config or {}
    host = cfg.get("host") or os.environ.get("SMTP_HOST")
    user = cfg.get("user") or os.environ.get("SMTP_USER")
    password = cfg.get("password") or os.environ.get("SMTP_PASSWORD")
    # Fail fast, in plain language: the operator explicitly turned
    # test mode OFF but forgot the credentials. That must be a
    # FAILED record, not a "test-logged" one — otherwise they
    # would think the mail went out when nothing was even tried.
    # (is_test_mode() still reports True here, which is the safe
    # default: nothing is sent either way.)
    test_flag_off = not _parse_bool(
        os.environ.get("EMAIL_TEST_MODE", "true"), default=True)
    if test_flag_off and not is_test and not (host and user and password):
        return outbox.add({**base, "status": "failed",
                           "note": "SMTP not configured: missing SMTP_HOST/SMTP_USER/SMTP_PASSWORD. "
                                   "EMAIL_TEST_MODE was set to false, but without credentials the "
                                   "send stayed safe — nothing was sent. See docs/EMAIL-SETUP.md."})
    if is_test_mode() or is_test:
        return outbox.add({**base, "status": "test-logged",
                           "note": "TEST MODE — logged only, no email sent."})
    port = int(cfg.get("port") or os.environ.get("SMTP_PORT", "587"))
    from_addr = cfg.get("from") or _smtp_from() or user
    use_tls = _parse_bool(
        cfg.get("use_tls", os.environ.get("SMTP_USE_TLS", "true")),
        default=True)
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with smtplib.SMTP(host, port, timeout=30) as server:
                if use_tls:
                    server.starttls()
                server.login(user, password)
                server.send_message(msg)
            return outbox.add({**base, "status": "sent", "attempts": attempt,
                               "note": "Sent via SMTP."})
        except Exception as exc:
            last_error = _explain_smtp_error(exc)
            if attempt < MAX_ATTEMPTS:
                sleep(RETRY_BACKOFF_SECONDS[attempt - 1])
    return outbox.add({**base, "status": "failed", "attempts": MAX_ATTEMPTS,
                       "note": f"SMTP send failed after {MAX_ATTEMPTS} attempts: {last_error}"})


def make_email_fallback(alert, recipients=None, outbox=None,
                        smtp_config=None, user_store=None):
    """Build the email-fallback callback that sms_provider.send_sms
    expects: ``callback(alert_id=..., body=..., is_test=...)``.

    When SMS fails 3 times, the callback sends the REAL formatted
    alert email (subject + body from format_alert_email) to the
    recipients — not the SMS text. ``recipients`` defaults to the
    alert-email recipients: every health-authority user when a
    user_store is given (see get_alert_email_recipients), else
    the env addresses. In test mode it test-logs, exactly like a
    direct send. The callback never raises: a failed email is an
    outbox record, so a broken mail setup can never break the
    SMS retry path.
    Returns the callback; call it only from the SMS fallback.
    """
    recipients = list(recipients) if recipients is not None \
        else get_alert_email_recipients(user_store=user_store)

    def _fallback(alert_id=None, body=None, is_test=True):
        try:
            return send_alert_email(alert, recipients, outbox=outbox,
                                    smtp_config=smtp_config)
        except Exception as exc:  # never raise out of the SMS path
            box = outbox or InMemoryEmailOutbox()
            return [box.add({"alert_id": alert_id, "channel": "email",
                             "recipient": ",".join(recipients),
                             "subject": None, "body": None,
                             "status": "failed", "attempts": 0,
                             "provider_msg_id": None, "next_retry_at": None,
                             "cost_estimate": 0, "is_test": bool(is_test),
                             "note": f"Email fallback failed: {exc}"})]

    return _fallback


def send_alert_email(alert, recipients, outbox=None, smtp_config=None,
                     sleep=time.sleep):
    """Send an alert email to each recipient address. Returns the
    list of outbox records — ONE record per recipient, so each
    address has its own sent/failed/test-logged status."""
    outbox = outbox or InMemoryEmailOutbox()
    subject, body = format_alert_email(alert, is_test=bool(alert.get("is_test", True)))
    return [send_email(r, subject, body, alert_id=alert.get("id"),
                       is_test=bool(alert.get("is_test", True)),
                       outbox=outbox, smtp_config=smtp_config, sleep=sleep)
            for r in recipients]


def send_alert_email_to_health_authorities(alert, user_store=None,
                                           outbox=None, smtp_config=None,
                                           sleep=time.sleep):
    """The single entry point for alert emails: resolve the
    recipients (every health-authority user + the ALERT_EMAIL_TO
    admin copy) and send one email per recipient.

    Returns (records, summary): records is the per-recipient
    outbox list from send_alert_email; summary is a plain dict
    with the recipient count, the masked addresses, and who was
    skipped and why — safe to log and to show on the Admin
    screen. A TEST alert is always test-logged, never sent,
    whatever the recipients are.
    Future send paths should call this, not send_alert_email
    with a hand-built list."""
    recipients, skipped = ([], [])
    if user_store is not None:
        try:
            # list_users() (not list_health_authority_emails()) so
            # the summary can say WHO was skipped and why — the
            # filtered list cannot tell a viewer from an opt-out.
            if hasattr(user_store, "list_users"):
                users = user_store.list_users()
            else:
                users = user_store.list_health_authority_emails()
            recipients, skipped = resolve_health_authority_email_recipients(
                users, extra_emails=_env_extra_emails())
        except Exception:
            recipients, skipped = [], []
    if not recipients:
        recipients = _env_extra_emails() or [DEFAULT_ALERT_EMAIL_TO]
    records = send_alert_email(alert, recipients, outbox=outbox,
                               smtp_config=smtp_config, sleep=sleep)
    summary = {"recipient_count": len(recipients),
               "recipients_masked": [mask_email(r) for r in recipients],
               "skipped": skipped}
    return records, summary
