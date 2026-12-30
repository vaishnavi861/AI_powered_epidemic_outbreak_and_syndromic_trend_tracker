# Email alerts — free setup guide (Gmail SMTP)

Email is the **free** alert channel. Gmail SMTP costs nothing —
about 500 emails a day free, far more than a demo or a pilot
needs. Telegram is free too (see `docs/TELEGRAM-SETUP.md`) —
it is the default phone channel; SMS is the only channel that
costs money (~Rs 0.15–0.25 per SMS) and is now only a paid
fallback when no Telegram bot is configured. Email is free,
in-app alerts are free, and test mode is free.

Status: built and tested in TEST MODE only. No real email has
been sent from this build. Live sending needs the steps below
and the user's go-ahead for **one** test to her own addresses.

## Who gets the email — every health-authority user, not one mail

**Rule (Dec 2026): anyone who joins with a health-authority role
gets alert emails.** Recipients are computed at send time from
the `users` table — there is no separate list to maintain and no
`.env` edit when someone joins.

| Role | Gets alert emails? |
|---|---|
| `admin` | Yes |
| `state_officer` | Yes |
| `district_officer` | Yes |
| `clinic_staff` (hospital / clinic staff) | Yes |
| `viewer` (read-only) | **No** |

A user also needs: an active account, a valid email address
(the login address — it can never be missing), and not to have
opted out of alert emails (`users.email_opt_out`, migration
011). Joining with a health-authority role IS the opt-in for
email — there is no separate consent flag for email. SMS/phone
contact still needs consent (see `docs/ALERTS.md`).

`ALERT_EMAIL_TO` is now only an **extra admin copy**, added on
top of the users — it is no longer the only recipient. When it
is not set, the demo default is still `vaishnavia229@gmail.com`
(the user's own alert address). When the users table is empty,
the env addresses (or the demo default) are used on their own,
so an alert is never silently dropped to zero recipients.
Full addresses are never written to logs: only the count and
masked addresses (`v***@gmail.com`) — see `mask_email()` in
`build/backend/email_provider.py`.

## How a new health-authority user starts getting emails

There is no signup flow — an admin adds users. The new user
gets alert emails from the **next alert onwards**, automatically.

1. **First admin only:** `python scripts/create_admin.py --email
   vaishnavia229@gmail.com --name "G. Vaishnavi"` (password is
   prompted interactively, never in chat). This only works when
   the users table is empty.
2. **Every later user:** an admin calls `POST /auth/v2/register`
   (admin only) with `email`, `name`, `password` (min 10 chars,
   letters + digits), `role`, and `district` / `state_ut` for
   district / state roles. Example:
   ```
   POST /auth/v2/register
   {"email": "officer@example.in", "name": "District Officer",
    "password": "Password123", "role": "district_officer",
    "district": "Pune", "state_ut": "Maharashtra"}
   ```
   A user created with a health-authority role is a recipient
   from the next alert. A user created as `viewer` is not.
3. **Check who gets mail:** an admin calls
   `GET /auth/v2/alert-recipients` — count, masked addresses,
   roles, and who was skipped and why. No full address list is
   ever shown in an API response.

## Role changes and opting out

- **Role change:** an admin calls `PUT /auth/v2/users/{email}`
  with `{"role": "viewer"}` (or a new health-authority role).
  It takes effect on the **next alert**: changing a role to
  `viewer` stops alert emails; changing it to a health-authority
  role starts them. No list to edit.
- **Opt out:** an admin calls
  `POST /auth/v2/users/{email}/email-opt-out` with
  `{"email_opt_out": true}` — or the same field on the PUT above.
  That user stops getting alert emails from the next alert.
  Opting out never deactivates the account and never stops
  login; `{"email_opt_out": false}` turns the emails back on.
- **Deactivation:** `PUT /auth/v2/users/{email}` with
  `{"active": false}` stops login AND alert emails.

## What you need — every health-authority user, one number

| Item | Where it comes from |
|---|---|
| **Alert emails go to every health-authority user** (see the role table above) — no per-user setup | The `users` table, at send time |
| **One extra admin copy** — `ALERT_EMAIL_TO`, default `vaishnavia229@gmail.com` (her own alert address; see below) | Already set as the default — no setup needed to receive the demo mail |
| **A Gmail account to send FROM** — any Gmail account; it can be the same address | Google account |
| **Gmail App Password** — 16 characters, for Mail | Google Account > Security > 2-Step Verification > App passwords (steps below). A Gmail login for `vaishnavia229@gmail.com` is saved in the Secure Vault — but the App Password still has to go into `.env` as `SMTP_PASSWORD` on her laptop / Render (or be approved for use) before any real email is sent. Never paste it in chat. |
| **One phone number** (for the SMS part of the one test) — her own number only, E.164: `+919182986020` (10-digit mobile 9182986020) | Her own phone, supplied by her — never invented, never in code as a default |

No other credentials are needed. There is no password in this
project for email — the App Password is the only secret, and it
lives only in `.env`.

## Free Gmail setup — exact steps

### 1. Turn on 2-Step Verification (free, 2 minutes)

1. Sign in to Google with the Gmail account that will send
   the alerts (it can be her own Gmail).
2. Go to **Google Account > Security > 2-Step Verification**
   and turn it on. App Passwords do not exist without it —
   Gmail refuses them with error 535 (see Troubleshooting).

### 2. Create a 16-character App Password for Mail (free)

1. In the same Google Account, go to **Security > App passwords**
   (search "App passwords" in Google Account if it is hidden).
2. App name: type `Epidemic Tracker` (any name; it is only a label).
3. Google shows a **16-character password**, e.g.
   `abcd efgh ijkl mnop`. Copy it. The spaces do not matter —
   `abcdefghijklmnop` works the same.
4. This is **NOT** the normal Gmail password. Never use the
   normal password as `SMTP_PASSWORD` — Gmail rejects it with
   error 535, and it would expose the whole account.

### 3. Put it ONLY in `.env` (never in chat, never in the repo)

In the repo-root `.env` (copy `.env.example` first if there is
no `.env` yet), fill in section 4:

```
# --- Email alerts (free, Gmail SMTP) ---
EMAIL_TEST_MODE=true
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=tracker.demo@gmail.com
SMTP_PASSWORD=abcd efgh ijkl mnop
SMTP_USE_TLS=true
ALERT_EMAIL_FROM=tracker.demo@gmail.com
ALERT_EMAIL_TO=vaishnavia229@gmail.com
```

Replace `SMTP_USER` / `ALERT_EMAIL_FROM` with the Gmail
account that sends, and `SMTP_PASSWORD` with the App Password
from step 2. `ALERT_EMAIL_TO` already defaults to
`vaishnavia229@gmail.com`, so that line can be left as shown.
`.env` is git-ignored — it is never committed. If the App
Password is ever pasted into a chat, screenshot or repo, revoke
it in Google Account > Security > App passwords and make a new one.

For the Telegram half of the one test, in the same `.env`
(free — see `docs/TELEGRAM-SETUP.md` for the BotFather steps):

```
TELEGRAM_TEST_MODE=false
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_IDS=<her chat id, e.g. 123456789>
```

One chat only for the demo — her own Telegram, started with
`/start`. See `get_single_telegram_chat_id()` in
`build/backend/telegram_provider.py`: it returns the chat id
only when exactly one well-formed id is listed, and says in
plain language when none is configured, when one is badly
formatted, or when more than one is listed. No chat id is ever
invented. SMS (MSG91 / Gupshup / Twilio) is only the paid
fallback now — see `build/backend/SMS-SETUP.md`.
Restart the backend after editing `.env` so it re-reads the values.

### 4. Check the setup before sending anything

```
cd build/backend
python -c "from email_provider import smtp_config_status; print(smtp_config_status())"
```

It prints `test_mode`, `configured` (True only when host,
user and password are all set), `missing` (the missing fields,
named in plain language — no password value is ever printed),
`from`, and `recipients`. Fix anything it lists before the
one test. `scripts/check_env.py` shows the same status for
the whole `.env`.

## How email sending works

- **Test mode (default, `EMAIL_TEST_MODE=true`):** every email
  is written to the outbox with status `test-logged` and
  **nothing is sent** — whatever the alert, whatever the
  credentials. A TEST alert (`is_test=True`) is always
  test-logged, even in live mode: test data can never trigger
  a real message through the alert path.
- **Live mode (`EMAIL_TEST_MODE=false` + credentials):** the
  mail is sent via SMTP (Gmail, TLS, port 587). A live send is
  tried **up to 3 times** (backoff 1s, 5s), like SMS; after the
  3rd failure the outbox record says so in plain language
  (see Troubleshooting) and the alert itself is still saved —
  a broken mail setup can never stop an alert being recorded.
- **Fail fast:** `EMAIL_TEST_MODE=false` with credentials
  missing does **not** silently log test mode — it records a
  `failed` delivery saying which setting is missing, so the
  operator knows the mail did not go out.
- **SMS fallback:** when SMS fails 3 times, the SMS provider
  calls the email fallback. `make_email_fallback(alert,
  recipients, outbox)` in `email_provider.py` builds that
  callback — it sends the **real formatted alert email**
  (subject + body), not the SMS text, to the recipients.
  Covered by `tests/test_email_alerts.py`.
- **Outbox statuses:** `queued` / `sent` / `delivered` /
  `failed` / `test-logged`. The dashboard must render them
  honestly: `test-logged` means logged only, nothing sent.

## What the email says — the Pune TEST alert, verbatim

For the Pune 60-case Urgent alert, week of 2026-12-14
(`build/backend/tests/test_email_alerts.py`,
`test_pune_test_alert_email_verbatim`):

Subject:

> TEST ALERT — Urgent: Dengue in Pune, Maharashtra (week of 2026-12-14)

Body:

> TEST ALERT — Urgent: Dengue in Pune, Maharashtra (week of 2026-12-14)
>
> 60 cases today vs 10.0 average.
>
> Level: Urgent
> District: Pune, Maharashtra
> Disease: Dengue
> Week: 2026-12-14
> Counts: {'cases_today': 60, 'baseline_4w_avg': 10.0, 'threshold': 50}
> Data dates: 2026-12-14..2026-12-20
> Source: clinic
>
> This is TEST data, not a real outbreak.
>
> Act: open the tracker dashboard, acknowledge the alert, and follow the district response plan.

Real (non-test) alerts start `OUTBREAK ALERT — ` instead, and
the body says "This is based on reported data. Verify with the
district surveillance officer before acting." Bed alerts put
the hospital and the free/total beds in the subject, e.g.
"TEST ALERT — Urgent: Beds at DEMO Test Hospital Pune, Pune,
Maharashtra (8 free of 100, reported 2026-12-14)".

## Troubleshooting — the errors Gmail actually gives

| What the outbox record says | What it means, what to do |
|---|---|
| `SMTP error 535: Gmail refused the login` | The App Password is wrong, or the **normal** Gmail password was used instead of an App Password, or 2-Step Verification is off. Turn on 2-Step Verification and make a **new** App Password for Mail; paste it into `.env` as `SMTP_PASSWORD`. |
| `SMTP error 534` | Gmail wants a browser sign-in first. Sign in to that Gmail account in a browser, then create the App Password there. |
| `SMTP error 550 / 553` | Gmail rejected the recipient address. Check `ALERT_EMAIL_TO` is a real address, spelled correctly. |
| `Could not reach the mail server` | Wrong host/port, or no internet. Check `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`. |
| TLS failure | Check `SMTP_USE_TLS=true` and port 587 for Gmail. |
| `SMTP not configured: missing ...` | `EMAIL_TEST_MODE` was set to `false` but a credential is missing. The send stayed safe — nothing was sent. Fill in the missing line from step 3. |

## The ONE real test — only with her go-ahead, to her own mail + her own Telegram only

Do NOT run this until Vaishnavi says go and gives her own
chat id. One email + one Telegram message, to her own accounts
only, never to an unconsented address.

**Important — why this test does not go through the alert path:**
a TEST alert can never trigger a real message through
`notify_alert` — by design, the alert's `is_test=True` forces
`test-logged`, even in live mode.
That is what keeps demo data safe. So the one real test calls
the providers **directly**, with `is_test=False`, using the
TEST-labelled message text (subject starting `TEST ALERT`,
Telegram message starting `TEST ALERT URGENT:`) — the message
itself is still labelled TEST, only the *send* is real. (The
same trap applies to the Telegram one-test commands in
`TELEGRAM-SETUP.md`: a TEST alert passed through
`notify_alert` will only ever test-log.)

1. In `.env`, set `EMAIL_TEST_MODE=false` and
   `TELEGRAM_TEST_MODE=false` (Telegram first, free — see
   `docs/TELEGRAM-SETUP.md`), with her chat id as the **only**
   entry in `TELEGRAM_CHAT_IDS`.
2. From `build/backend`, with the project venv active:
   ```
   python -c "
   from email_provider import send_email, format_alert_email
   from datetime import date
   alert = {'id': 1, 'district_id': 422, 'district_name': 'Pune',
            'state_ut': 'Maharashtra', 'disease': 'Dengue',
            'period_start': date(2026, 12, 14), 'period_end': date(2026, 12, 20),
            'level': 'Urgent', 'plain_reason': '60 cases today vs 10.0 average.',
            'counts_json': {'cases_today': 60, 'baseline_4w_avg': 10.0, 'threshold': 50},
            'data_dates': '2026-12-14..2026-12-20', 'source': 'clinic', 'is_test': True}
   subject, body = format_alert_email(alert, is_test=True)
   print(send_email('vaishnavia229@gmail.com', subject, body, alert_id=1, is_test=False))
   "
   ```
   Expect one outbox record with status `sent` and one email
   arriving at `vaishnavia229@gmail.com` starting
   `TEST ALERT — Urgent: Dengue in Pune...`.
3. For the Telegram half, from the same folder:
   ```
   python -c "
   from telegram_provider import send_telegram
   print(send_telegram('<her chat id>',
                       'TEST ALERT URGENT: Dengue surge in Pune, week of 2026-12-14. '
                       '60 cases, above the alert level of 50. '
                       'This is TEST data, not a real outbreak. '
                       'Check the tracker dashboard immediately.',
                       alert_id=1, is_test=False))
   "
   ```
   Expect one outbox record with status `sent` and one Telegram
   message arriving on her phone starting `TEST ALERT URGENT:`.
   If it fails, read the record's `note` — Telegram 401 means a
   bad bot token, 403 means she never pressed Start on the bot,
   400 means a bad chat id (see `docs/TELEGRAM-SETUP.md`).
4. **Immediately set `EMAIL_TEST_MODE=true` and
   `TELEGRAM_TEST_MODE=true` again in `.env`** until live sending
   is approved. A test send is a test of the plumbing, not
   approval to send live alerts.

## What is still needed to send a real alert

Nothing else is missing in code — every alert path is wired
(see `docs/ALERTS.md`, "Alert paths — audit"). Only these four
things are still needed from Vaishnavi:

1. **Gmail App Password in `.env` as `SMTP_PASSWORD`.** A Gmail
   login for `vaishnavia229@gmail.com` is saved in the Secure
   Vault, but it cannot be read back — she must put the
   16-character App Password into `.env` on her laptop /
   Render herself (never in chat, never in the repo).
2. **Telegram bot token + her chat id in `.env`** (free —
   see `docs/TELEGRAM-SETUP.md`: make the bot with @BotFather,
   start it, put `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_IDS`
   in `.env`). No MSG91, no credits, no DLT.
3. **Her go-ahead for ONE test** — one email + one Telegram
   message to her own mail (`vaishnavia229@gmail.com`) and her
   own Telegram chat only, using the procedure above — then
   test mode back on immediately.
4. **Run migrations 011 and 012 on every database before
   deploying** (`python db/migrate.py` — 011 adds
   `users.email_opt_out`, 012 adds
   `alert_recipients.telegram_chat_id`). Without them, login
   and the recipient lookup fail on the missing columns.
