#!/usr/bin/env python3
"""Check the epidemic tracker's .env file and report what is set,
missing, or still in test mode.

Usage (repo root):
    python3 scripts/check_env.py
    python3 scripts/check_env.py --env path/to/.env

Reads the repo-root .env first, then build/backend/.env (the first
file that sets a key wins — same rule the app uses: environment
variables already set are never overwritten by a .env file).

This script NEVER prints a secret value. Secrets are reported only
as "set" or "missing" (JWT_SECRET also reports its length, so you
can see it meets the 32-character minimum). Non-secret settings
(provider names, ports, test-mode flags, caps) are shown as-is.

Exit code: 0 when the core is ready (database URL + a JWT secret
of 32+ characters); 1 when something core is missing; 2 when no
.env file exists at all.
"""

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# (name, kind, required-for-core, note)
# kind: "secret" (never printed), "setting" (value shown), "flag".
CHECKS = [
    ("DATABASE_URL", "secret", True,
     "Postgres connection string (native localhost, no Docker)"),
    ("POSTGRES_USER", "setting", False, "database user"),
    ("POSTGRES_DB", "setting", False, "database name"),
    ("POSTGRES_PORT", "setting", False, "database port"),
    ("JWT_SECRET", "secret", True,
     "signs login tokens — required, 32+ characters, no default"),
    ("JWT_EXPIRE_MINUTES", "setting", False, "login token lifetime, minutes"),
    ("EPIDEMIC_ENV", "setting", False, "development or production"),
    ("PHONE_ENCRYPTION_KEY", "secret", False,
     "optional — without it phone numbers are stored as NULL"),
    ("TELEGRAM_TEST_MODE", "flag", False,
     "true = nothing sent, logged only (safe default)"),
    ("TELEGRAM_BOT_TOKEN", "secret", False,
     "Telegram bot token from @BotFather (free phone channel)"),
    ("TELEGRAM_CHAT_IDS", "secret", False,
     "Telegram chat ids that get alert messages (shown as count only)"),
    ("SMS_PROVIDER", "setting", False, "msg91, twilio or mock"),
    ("SMS_TEST_MODE", "flag", False,
     "true = nothing sent, logged only (safe default)"),
    ("MSG91_AUTH_KEY", "secret", False, "MSG91 account key"),
    ("SMS_SENDER_ID", "setting", False, "DLT sender ID, 6 characters"),
    ("MSG91_TEMPLATE_ID_WARNING", "setting", False,
     "DLT template id for Warning alerts"),
    ("MSG91_TEMPLATE_ID_URGENT", "setting", False,
     "DLT template id for Urgent alerts"),
    ("TWILIO_ACCOUNT_SID", "secret", False, "Twilio, optional"),
    ("TWILIO_AUTH_TOKEN", "secret", False, "Twilio, optional"),
    ("TWILIO_FROM_NUMBER", "setting", False, "Twilio, optional"),
    ("ALERT_SMS_RECIPIENTS", "secret", False,
     "phone numbers that get alert SMSes (shown as count only)"),
    ("SMS_DAILY_CAP_RS", "setting", False, "max SMS spend per day, Rs"),
    ("SMS_MAX_PER_RECIPIENT_PER_DAY", "setting", False, "max SMS per recipient/day"),
    ("SMS_PAUSED", "flag", False, "true = queue only, nothing sent"),
    ("EMAIL_TEST_MODE", "flag", False,
     "true = no email sent, logged only (safe default)"),
    ("SMTP_HOST", "setting", False, "mail server, e.g. smtp.gmail.com"),
    ("SMTP_PORT", "setting", False, "mail server port"),
    ("SMTP_USER", "setting", False, "mail login"),
    ("SMTP_PASSWORD", "secret", False,
     "Gmail App Password, NOT your normal password"),
    ("ALERT_EMAIL_FROM", "setting", False, "address alerts come from"),
    ("ALERT_EMAIL_TO", "secret", False,
     "addresses that get alert emails (shown as count only)"),
    ("ALERT_ESCALATION_HOURS", "setting", False,
     "hours before an Urgent alert escalates (default 2)"),
]

SECRET_NAMES = {name for name, kind, _, _ in CHECKS if kind == "secret"}


def load_env_files(paths):
    """Load .env files into a dict (first file wins per key),
    expanding ${VAR} from keys already seen. Returns (values, found)."""
    values = {}
    found = []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.readlines()
        except FileNotFoundError:
            continue
        found.append(str(path))
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip("'\"")
            if not key or key in values:
                continue
            while "${" in value:
                start = value.find("${")
                end = value.find("}", start)
                if end == -1:
                    break
                var = value[start + 2:end]
                value = value[:start] + values.get(var, os.environ.get(var, "")) + value[end + 1:]
            values[key] = value
    # Real environment variables win over .env files.
    for key, value in os.environ.items():
        if key in {name for name, _, _, _ in CHECKS}:
            values[key] = value
    return values, found


def _is_true(value):
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def main():
    ap = argparse.ArgumentParser(description="Check the tracker's .env (never prints secrets).")
    ap.add_argument("--env", default=None, help="path to a .env file to check instead of the defaults")
    args = ap.parse_args()

    paths = [Path(args.env)] if args.env else [
        REPO_ROOT / ".env", REPO_ROOT / "build" / "backend" / ".env"]
    values, found = load_env_files(paths)

    if not found and not any(k in os.environ for k, _, _, _ in CHECKS):
        print("NO .env FILE FOUND")
        print(f"  Looked for: {paths[0]}")
        print("  Fix: cp .env.example .env   (in the repo root)")
        print("  Then fill in the marked lines — see docs/NEEDS_FROM_ME.md.")
        return 2

    print("Checked: " + (", ".join(found) if found else "(environment only, no .env file)"))
    print()

    core_ok = True
    groups = [("Database", CHECKS[0:4]), ("Login / backend", CHECKS[4:8]),
              ("SMS alerts", CHECKS[8:21]), ("Email alerts", CHECKS[21:28]),
              ("Alert behaviour", CHECKS[28:29])]
    for title, items in groups:
        print(f"--- {title} ---")
        for name, kind, required, note in items:
            raw = values.get(name, "")
            is_set = bool(str(raw).strip())
            if name == "JWT_SECRET":
                status = f"SET ({len(str(raw))} chars)" if is_set else "MISSING"
                if is_set and len(str(raw)) < 32:
                    status += " — TOO SHORT, must be 32+ characters"
                    core_ok = False
                if not is_set:
                    core_ok = False
            elif name in ("ALERT_SMS_RECIPIENTS", "ALERT_EMAIL_TO"):
                count = len([r for r in str(raw).split(",") if r.strip()]) if is_set else 0
                status = f"SET ({count} recipient{'s' if count != 1 else ''})" if is_set else "not set"
            elif kind == "secret":
                status = "SET" if is_set else "not set"
            else:
                status = str(raw) if is_set else "not set"
            mark = "!" if (required and not is_set) else " "
            print(f"  [{mark}] {name}: {status}   ({note})")
            if required and not is_set:
                core_ok = False
        print()

    db_url = values.get("DATABASE_URL", "")
    if "${" in db_url:
        print("WARNING: DATABASE_URL still contains an unexpanded ${...}.")
        print("  Check that POSTGRES_PASSWORD is set above it in .env.")
        core_ok = False
    # A URL like postgresql://epidemic:@localhost/... has an EMPTY
    # password — the ${POSTGRES_PASSWORD} expanded to nothing.
    # That counts as "database not configured", not "set".
    if "://" in db_url and "@" in db_url:
        userinfo = db_url.split("://", 1)[1].split("@", 1)[0]
        if ":" not in userinfo or not userinfo.split(":", 1)[1]:
            print("WARNING: DATABASE_URL has no password in it.")
            print("  Set POSTGRES_PASSWORD in .env (or let setup_native")
            print("  generate one), then re-run this check.")
            core_ok = False
    if "changeme" in db_url:
        print("WARNING: DATABASE_URL uses the 'changeme' password.")
        print("  Fine on a laptop nobody else can reach; set a real")
        print("  POSTGRES_PASSWORD before any shared or hosted run.")
    if "changeme" in values.get("POSTGRES_PASSWORD", ""):
        print("WARNING: POSTGRES_PASSWORD is 'changeme' (see above).")

    sms_test = _is_true(values.get("SMS_TEST_MODE", "true"))
    email_test = _is_true(values.get("EMAIL_TEST_MODE", "true"))
    telegram_test = _is_true(values.get("TELEGRAM_TEST_MODE", "true"))
    telegram_live_ready = bool(values.get("TELEGRAM_BOT_TOKEN")
                               and values.get("TELEGRAM_CHAT_IDS"))
    sms_live_ready = bool(values.get("MSG91_AUTH_KEY") or values.get("TWILIO_AUTH_TOKEN"))
    email_live_ready = bool(values.get("SMTP_HOST") and values.get("SMTP_USER")
                            and values.get("SMTP_PASSWORD"))
    print("--- Summary ---")
    print(f"  Telegram (free, default phone channel): {'TEST MODE — nothing is sent (safe)' if telegram_test else ('LIVE-READY' if telegram_live_ready else 'LIVE requested but NO bot token / chat ids — stays in test mode')}")
    print(f"  SMS (paid fallback, only when no Telegram token):  {'TEST MODE — nothing is sent (safe)' if sms_test else ('LIVE-READY' if sms_live_ready else 'LIVE requested but NO provider credentials — stays in test mode')}")
    print(f"  Email: {'TEST MODE — nothing is sent (safe)' if email_test else ('LIVE-READY' if email_live_ready else 'LIVE requested but SMTP is incomplete — stays in test mode')}")
    if core_ok:
        print("  Core: READY — database URL + JWT secret are set.")
        return 0
    print("  Core: NOT READY — fill in the lines marked [!] above,")
    print("        then re-run: python3 scripts/check_env.py")
    return 1


if __name__ == "__main__":
    sys.exit(main())
