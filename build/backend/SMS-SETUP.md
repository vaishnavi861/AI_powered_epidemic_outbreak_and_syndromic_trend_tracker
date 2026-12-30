# SMS alerts — setup guide (OPTIONAL paid fallback)

> **Dec 2026: SMS is no longer the default phone channel.**
> Telegram is the default — free, no DLT, no credits (see
> `docs/TELEGRAM-SETUP.md`). This file stays for the paid SMS
> fallback: it is used only when no Telegram bot token
> (`TELEGRAM_BOT_TOKEN`) is configured. Do not set up MSG91 /
> Gupshup / Twilio unless you specifically want SMS as well as
> Telegram.

SMS is Limit 3 of the tracker: until now an alert only appeared on the
dashboard. `sms.py` adds it. Nothing in `main.py` was changed — the
integrator wires one call into `POST /alerts/check` (see "Wiring it in").

## What you need — pick ONE provider first

MSG91 is the first choice for India. If Twilio is not working,
switch to MSG91 first — it is built for DLT from the start and
needs no trial-number verification. Gupshup is the second Indian
choice. Twilio is the optional fallback.

| Item | Where it comes from |
|---|---|
| **MSG91 (first choice)** — `MSG91_AUTH_KEY`, `SMS_SENDER_ID`, DLT template ids | Sign up at msg91.com, get DLT approval (sender ID + templates) |
| **Gupshup (second choice)** — `GUPSHUP_USERID`, `GUPSHUP_PASSWORD`, `GUPSHUP_PRINCIPAL_ENTITY_ID`, DLT template ids | Sign up at gupshup.io / enterprise.smsgupshup.com, get DLT approval |
| A Twilio account | Sign up at twilio.com/try-twilio (no credit card for the trial) |
| `TWILIO_ACCOUNT_SID` | Twilio Console dashboard — starts with `AC` |
| `TWILIO_AUTH_TOKEN` | Twilio Console dashboard — treat like a password, never share it |
| `TWILIO_FROM_NUMBER` | The phone number Twilio gives you (trial number, or a number you buy after upgrading) |
| Recipient numbers | The officers' mobile numbers, in E.164 format: `+91` + 10 digits, no spaces, e.g. `+91` followed by the officer's 10-digit mobile number |

No other credentials are needed. There is no password in this project
for SMS — each provider's key/token is the only secret, and it lives
only in `.env`.

## Twilio not working? Try this first

The user has not given an exact Twilio error yet, so do not assume
one — send the exact error message from the delivery record and the
Twilio path can be fixed too. Until then, check these in order:

1. **Is it in test mode?** `SMS_TEST_MODE=true` means nothing is
   ever sent, by design. A "not working" report with test mode on
   is the system working correctly — check the outbox record, it
   will say `test-logged`.
2. **Verified number?** On a trial account only the max 5 numbers
   verified in the Twilio Console can receive SMS. Any other
   number fails with **error 21608** — the delivery record says
   so in plain language. Verify the number in the Console first.
3. **Bad number?** Error **21211** means the number is not valid
   E.164 — it must be `+91` + 10 digits, no spaces or dashes.
4. **SID / token / from-number all present?** The provider fails
   fast if any one is missing. A token pasted into the SID field
   is caught ("does not look like a Twilio account SID — it
   starts with 'AC'"). Test credentials (`ACtest` / `SKtest`)
   cannot send real SMS. A missing from-number alone puts it
   back in test mode.
5. **DLT?** Twilio does NOT bypass TRAI DLT for India. Without
   a DLT-registered sender ID and approved template, an Indian
   SMS is rejected even with perfect Twilio credentials.
6. **Trial expired?** The trial lasts 30 days and 100 free SMS.
   After that, sending stops until you upgrade.
7. **Still stuck?** Switch provider — set `SMS_PROVIDER=msg91`
   (or `gupshup`) with that provider's credentials and run the
   one-test below. Do not keep retrying Twilio blindly: after 3
   failed attempts the message falls back to email, and the
   outbox record's `note` is the exact error to send for help.

## Twilio and TRAI DLT for India — read this first

**Twilio does NOT bypass TRAI DLT.** A Twilio SMS to an Indian
number still needs a DLT-registered sender ID and a DLT-approved
template, and the body must match that template exactly. The code
enforces this: `sms_provider.py` validates every message against
`REGISTERED_TEMPLATES` before sending, and refuses a mismatch
(logged, nothing sent). Until DLT approval exists, keep
`SMS_TEST_MODE=true` — Twilio stays in test mode and nothing is
sent, whatever `SMS_PROVIDER` says.

Trial accounts have two more limits that will bite first:
- **Verified recipients only, maximum 5 numbers.** Every officer
  who should get a trial SMS must be verified first in the Twilio
  Console (Twilio texts them a code). Any other number fails with
  **Twilio error 21608**, which the delivery record now explains
  in plain language ("the recipient number is not verified …
  verify the number in the Twilio Console").
- **30 days, 100 free SMS.** After that the trial expires.

So the order is: (1) create the Twilio account, (2) verify your
own number in the Console, (3) send ONE test SMS to your own
number only (steps below), (4) get DLT sender + template approval
for India, (5) only then set `SMS_TEST_MODE=false`. MSG91 remains
the first choice for India — it is built for DLT from the start;
Twilio is the optional fallback, not a shortcut around DLT.

## Choosing a provider

| `SMS_PROVIDER` | What happens | When to use it |
|---|---|---|
| `mock` (default in `sms.py`) | Records to `sms_outbox.json`, sends nothing | Demos, Review, any test |
| `msg91` (default in `sms_provider.py`) | Sends via MSG91, DLT sender + template ids | **Live alerts in India — first choice**, after DLT approval |
| `gupshup` | Sends via Gupshup, DLT entity + template ids | Live alerts in India — second choice, if MSG91/Twilio fail |
| `twilio` | Sends via Twilio, env credentials only | Optional fallback, after the trial + DLT steps above |

### Provider comparison (India, checked 27 Dec 2026)

| | MSG91 | Gupshup | Twilio |
|---|---|---|---|
| Order to try | **1st** | 2nd | 3rd / fallback |
| India DLT | Built in — sender ID + template id on every request | Built in — `principalEntityId` + `dltTemplateId` on every request | Does NOT bypass DLT — sender + template still needed |
| API | `POST https://control.msg91.com/api/v5/sms`, JSON, `authkey` header | `GET https://enterprise.smsgupshup.com/GatewayAPI/rest?method=SendMessage…`, query params, no SDK | Twilio library or `POST api.twilio.com/…/Messages.json`, HTTP Basic |
| Credentials needed | `MSG91_AUTH_KEY`, `SMS_SENDER_ID`, `MSG91_TEMPLATE_ID_WARNING/_URGENT` | `GUPSHUP_USERID`, `GUPSHUP_PASSWORD`, `GUPSHUP_PRINCIPAL_ENTITY_ID`, `GUPSHUP_DLT_TEMPLATE_ID_WARNING/_URGENT` (or the MSG91 template ids) | `TWILIO_ACCOUNT_SID` (starts `AC`), `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` |
| Cost model | Pay per SMS, credits (top-up) | ~Rs 0.15/SMS + 18% GST, per submitted message | Trial: 100 free SMS, 30 days; then paid, per message |
| Trial / limits | No free trial SMS as such — buy credits; no verified-recipient limit | No verified-recipient limit like Twilio's | **Trial: max 5 verified recipients only** (error 21608 otherwise), 30 days, 100 SMS |
| Typical failure | 401 bad auth key, 402 no balance, 400 template/DLT mismatch — all explained in plain language in the delivery record | 102 bad user ID / password — explained in plain language; DLT rejection when entity/template ids are missing | 21608 unverified recipient, 21211 bad number — explained in plain language |
| Weakness | Needs DLT approval + credits before any live send | Credentials travel as URL query parameters — keep them in `.env` only, never paste a request URL | Trial limits + DLT still needed; a global provider, not India-first |

TextLocal was considered and **rejected**: its India platform was
decommissioned on 31 Oct 2025, so `api.textlocal.in` no longer
sends in India. Vonage was considered and not picked: a global
provider with no DLT-native Indian flow, offering nothing Twilio
does not already offer.

`get_provider()` in both `sms.py` and `sms_provider.py` accepts
`mock` / `msg91` / `gupshup` / `twilio` (sms_provider) and `mock` /
`gupshup` / `twilio` (sms.py). An unknown name raises `ValueError`
instead of silently falling back to another provider. Test mode is
ON unless `SMS_TEST_MODE` is explicitly `false`/`0` **and** the
chosen provider's credentials are all present — for MSG91 that
means the auth key, for Gupshup user ID **and** password, for
Twilio SID **and** token **and** from-number; a missing credential
alone puts it back in test mode.

## Where the credentials go

1. In `build/backend/`, copy the template: `cp .env.example .env`
2. In `.env`, set **one** provider (MSG91 first):
   ```
   SMS_PROVIDER=msg91
   MSG91_AUTH_KEY=...        (from the MSG91 dashboard)
   SMS_SENDER_ID=EPIDEM      (6 characters, exactly as registered on DLT)
   MSG91_TEMPLATE_ID_WARNING=...
   MSG91_TEMPLATE_ID_URGENT=...
   ALERT_SMS_RECIPIENTS=+91<officer-1-mobile>,+91<officer-2-mobile>
   ```
   Or, for Gupshup instead:
   ```
   SMS_PROVIDER=gupshup
   GUPSHUP_USERID=...        (numeric user ID from Gupshup)
   GUPSHUP_PASSWORD=...      (Gupshup account password — treat like a password)
   GUPSHUP_PRINCIPAL_ENTITY_ID=...   (from your DLT operator portal)
   GUPSHUP_DLT_TEMPLATE_ID_WARNING=...
   GUPSHUP_DLT_TEMPLATE_ID_URGENT=...
   SMS_SENDER_ID=EPIDEM      (same 6-character DLT sender ID, sent as "mask")
   ALERT_SMS_RECIPIENTS=+91<officer-1-mobile>
   ```
   The Gupshup DLT template ids may be left blank if the MSG91
   template ids are set — they are the same DLT ids, and Gupshup
   falls back to them. Never paste a Gupshup request URL anywhere:
   its user ID and password travel in the URL query string.
   Or, for Twilio instead:
   ```
   SMS_PROVIDER=twilio
   TWILIO_ACCOUNT_SID=AC...   (your real SID)
   TWILIO_AUTH_TOKEN=...      (your real token)
   TWILIO_FROM_NUMBER=+1...   (your Twilio number)
   ALERT_SMS_RECIPIENTS=+91<officer-1-mobile>,+91<officer-2-mobile>
   ```
   Replace the `<...>` placeholders with the real officers'
   numbers (E.164, `+91` + 10 digits). No real phone number
   belongs in this repo — recipients live only in `.env`.
3. `.env` is git-ignored — it is never committed. If you ever paste
   `.env` contents into a chat, screenshot or repo, revoke the key /
   token / password in the provider's dashboard immediately and
   generate a new one.
4. Restart uvicorn so it re-reads `.env`.

## Switching providers

- **Mock (default):** `SMS_PROVIDER=mock` or unset. `send_sms()` writes
  every message to `build/backend/sms_outbox.json` and sends nothing.
  This is what the sandbox tests use, and what you should use for
  every demo and Review — nobody gets a surprise text.
- **MSG91:** `SMS_PROVIDER=msg91` + auth key + sender ID + DLT
  template ids. First send one test to your own number (steps
  below) and check it arrives before wiring it into alerts.
- **Gupshup:** `SMS_PROVIDER=gupshup` + user ID + password +
  principal entity ID + DLT template ids. Same one-test first.
- **Twilio:** `SMS_PROVIDER=twilio` + the three credentials above.
  First send one test: run `python -c` with `send_sms()` to your own
  verified number and check it arrives before wiring it into alerts.
- **Going back:** set `SMS_PROVIDER=mock` again and restart. No code
  change either way.

## Twilio free-trial limits (checked 25 Dec 2026, twilio.com/docs/usage/trials)

- **30 days**, then the trial expires — upgrade in the Console before
  it ends or sending stops. No credit card is needed to start the trial.
- **100 free SMS messages** (plus 100 WhatsApp, 75 voice minutes,
  3,000 emails, 40 verifications — separate pools).
- **Verified recipients only, maximum 5 numbers**, and only in your
  sign-up country (India, for a number registered with an Indian
  phone). Every officer who should get a trial SMS must be verified
  first in the Console (Twilio texts them a code). An unverified
  number fails with error 21608.
- **Shared trial number** — Twilio assigns it; you cannot keep it
  when you upgrade. After upgrading you buy your own number.
- Trial messages may have to use Twilio's templates / carry a trial
  prefix — check the Console if a trial message looks different from
  what `format_alert_sms()` produced. The mock outbox always shows
  the exact text the code produced, so compare the two.

What this means for the project: the trial is enough for a demo and
for Review (100 SMS is far more than a review needs), but it is NOT a
production alert channel — 5 verified recipients, 30 days, and no
guarantee of delivery. A real deployment needs a paid Twilio account
(or an Indian SMS gateway such as the government's NIC SMS gateway /
MSG91 / Gupshup — a decision for the health authority, not this
project), a purchased sender ID, and DLT registration for India.

## Wiring it in — done (Dec 2026, `alert_notify.py`)

Every alert path now calls one shared dispatcher,
`alert_notify.notify_alert(alert, user_store, sms_store, outbox,
config)` — mail to every health-authority user + SMS for Urgent
alerts, through the same gate (test mode, retries, caps, pause,
per-recipient outbox records). The old one-call snippet below
(`sms.send_alert_notifications`, mock-only, email not wired) is
retired: `main.py` no longer uses it for delivery.

```python
from alert_notify import notify_alert
notification = notify_alert(alert, user_store=user_store,
                            outbox=outbox, config=config)
# notification = {"paused", "sms": [...], "email": [...],
#                 "email_summary": {...}, "note": ...}
```

`notify_alert` never raises for a failed send — a failure is a
record inside the returned lists, so a broken mail/SMS setup
can never stop the alert itself being saved. See
`docs/ALERTS.md`, "Alert paths — audit", for which path calls
it where.

## The delivery-status object (what the dashboard shows)

```json
{
  "alert_id": 1,
  "is_test": false,
  "channels": {
    "dashboard": {"status": "sent", "note": "Alert row saved; shown on the dashboard."},
    "email": {"status": "not_configured", "note": "Gmail is the connected mailbox; ..."},
    "sms": {"status": "sent" | "not_configured" | "failed",
            "provider": "mock" | "twilio",
            "recipients": [ {"to": "...", "status": "sent", "message_id": "SM..."} ]}
  }
}
```

Status values are exactly `sent` / `not_configured` / `failed`, per
channel. The dashboard must render them honestly:
- `SMS: not configured` — no credentials / no recipients yet (the
  normal state until Twilio is set up).
- `SMS: sent (test mode)` — mock provider; recorded in
  `sms_outbox.json`, nothing really sent.
- `SMS: sent` — Twilio accepted it (with the `SM...` message id).
- `SMS: failed` — Twilio rejected it; the record's `error` says why
  (usually error 21608, unverified recipient, on trial accounts).

## The email path (implemented — see docs/EMAIL-SETUP.md)

Email is the **free** channel (Gmail SMTP, about 500 emails/day
free). It is implemented in `build/backend/email_provider.py`:
SMTP via env vars only, test mode logs only, live sends retry
up to 3 times with plain-language SMTP errors (535 = wrong App
Password / 2-Step Verification off, 534, 550/553, connection
failures), `validate_smtp_config()` / `smtp_config_status()`
for a fail-fast setup check, and `make_email_fallback()` — the
real callback `send_sms` calls after 3 failed SMS attempts,
which sends the formatted alert email, not the SMS text.
`ALERT_EMAIL_TO` defaults to the user's own alert address
(`vaishnavia229@gmail.com`) when unset; `EMAIL_TEST_MODE=true`
is the default and a TEST alert is always test-logged, even in
live mode. **No real email has been sent from this build** —
the one-test procedure (one email to her own address only) is
in `docs/EMAIL-SETUP.md`. Rules for the integrator:
- Subject starts `TEST ALERT — ` when the data is synthetic or from
  an ingested test week, otherwise `OUTBREAK ALERT — `.
- The body must state in plain language whether the cases are real
  (EpiClim / IDSP data) or synthetic test data, and which week the
  alert covers.
- The email channel is wired now (Dec 2026, `alert_notify.py`):
  it reports a real status (`sent` / `test-logged` / `failed`)
  per recipient, never a permanent `not_configured` — the
  dashboard must show that status, not pretend an email went
  out when it did not.

## What the SMS says

`format_alert_sms(alert)` produces one short plain-language message
(about 2 SMS segments), e.g. for the synthetic TEST week:

> TEST ALERT: Dengue surge in Maharashtra, week of 2026-12-14.
> 180 cases expected, above the alert level of 20. This is TEST
> data, not a real outbreak. 180 cases in the week of 2026-12-14,
> above the threshold of 20.0 (2x the prior-4-week average of 10.0).
> Check the tracker dashboard for details.

Real alerts start `OUTBREAK ALERT:` instead, and never carry the
"TEST data" line. The word TEST is first so a drill can never be
mistaken for a real outbreak.

## Testing (mock mode — no real SMS, no Twilio call)

```
cd build/backend
python sms.py            # sends 2 mock messages, prints the delivery records
cat sms_outbox.json      # the recorded outbox
```

Expected: provider `mock`, two records with `status: "sent"`,
`mock_id` values like `mock-...`, and the alert SMS starting
`TEST ALERT:`. Nothing leaves the machine.

The same check through the Stage 4 provider (MSG91/Gupshup/Twilio
interface, test mode) is covered by the tests — no network call:

```
cd build/backend
python -m pytest tests/test_twilio.py tests/test_sms_providers.py -v
```

`test_sms_providers.py` (30 tests) covers MSG91 and Gupshup:
MSG91 success, HTTP 200 with `{"type": "error"}` reported as
failed (never sent), 401/402/400 in plain language, network
failure as a failed record; Gupshup `success | <id>`, error 102
in plain language, DLT template-id mapping, and the Pune TEST
flow (60-case Urgent alert, week of 2026-12-14) through the
Gupshup adapter in test mode — logged as `test-logged`, and the
test fails loudly if any code path touches the network.
`test_twilio.py` (24 tests) includes the same Pune TEST flow
through the Twilio adapter.

## The ONE real test — only with her go-ahead, to her own number only

Do NOT run this until Vaishnavi says go and gives her own
number. One message, to that number only, never to an
unconsented number. Pick ONE provider — MSG91 first.

**Important — a TEST alert never sends through the alert path
(corrected 27 Dec 2026):** the one-test commands below were
first written passing the Pune TEST alert (`is_test: True`)
through `send_alert_sms`. That can only ever test-log — by
design, a TEST alert forces `test-logged` even in live mode,
so no SMS would actually arrive. The commands below now call
`send_sms` **directly** with `is_test=False`, using the
TEST-labelled message text (starting `TEST ALERT URGENT:`) —
the message itself is still labelled TEST, only the *send* is
real. The email half of the one test is in
`docs/EMAIL-SETUP.md` and uses the same direct-call pattern
(`send_email(..., is_test=False)`).

### MSG91 (first choice)

1. In the MSG91 dashboard, check the account has credits and
   the sender ID + templates are DLT-approved.
2. On her laptop, in `build/backend/.env` (never committed), set:
   ```
   SMS_PROVIDER=msg91
   SMS_TEST_MODE=false
   MSG91_AUTH_KEY=...      (from the MSG91 dashboard)
   SMS_SENDER_ID=EPIDEM    (6 characters, as registered on DLT)
   MSG91_TEMPLATE_ID_URGENT=...   (DLT template id)
   ALERT_SMS_RECIPIENTS=+91...  (her own number only, E.164)
   ```
3. From `build/backend`, with the project venv active, run
   the direct `send_sms` one-test (the provider comes from
   `SMS_PROVIDER` in `.env` — MSG91 here). Replace `+91...`
   with her own number only:
   ```
   python -c "from sms_provider import send_sms; print(send_sms('+91...', 'ALERT_URGENT', 'EPIDEM', 'TEST ALERT URGENT: Dengue surge in Pune, week of 2026-12-14. 60 cases, above the alert level of 50. This is TEST data, not a real outbreak. Check the tracker dashboard immediately.', params={'disease': 'Dengue', 'district': 'Pune', 'week': '2026-12-14', 'cases': '60', 'threshold': '50'}, alert_id=1, is_test=False))"
   ```
   Expect one outbox record with status `sent` and one SMS arriving on
   her phone starting `TEST ALERT URGENT:`.
4. If it fails: read the record's `note`. Error 401 means the
   auth key is wrong or expired. Error 402 means no balance —
   top up. Error 400 usually means the message does not match
   the DLT template, or the sender/template id is not
   registered. After 3 failed attempts the message falls back
   to email (see `docs/ALERTS.md`).
5. Immediately set `SMS_TEST_MODE=true` again in `.env` until
   live sending is approved.

### Gupshup (second choice)

1. In the Gupshup dashboard, check the principal entity ID and
   DLT templates are registered, and the account has balance.
2. On her laptop, in `build/backend/.env` (never committed), set:
   ```
   SMS_PROVIDER=gupshup
   SMS_TEST_MODE=false
   GUPSHUP_USERID=...      (numeric user ID from Gupshup)
   GUPSHUP_PASSWORD=...    (Gupshup password — treat like a password)
   GUPSHUP_PRINCIPAL_ENTITY_ID=...
   GUPSHUP_DLT_TEMPLATE_ID_URGENT=...
   SMS_SENDER_ID=EPIDEM
   ALERT_SMS_RECIPIENTS=+91...  (her own number only, E.164)
   ```
3. Run the same direct `send_sms` one-test as for MSG91 above
   (the provider comes from `SMS_PROVIDER=gupshup` in `.env`).
   Expect one outbox record with status `sent` and one SMS starting
   `TEST ALERT URGENT:`.
4. If it fails: read the record's `note`. Error 102 means the
   user ID or password is wrong. A DLT rejection means the
   entity/template ids are missing or not registered.
5. Immediately set `SMS_TEST_MODE=true` again in `.env` until
   live sending is approved. Never paste the Gupshup request
   URL anywhere — the password is in it.

### Twilio

Do NOT run this until Vaishnavi says go and gives her own
verified number. One message, to that number only, never to an
unconsented number.

1. In the Twilio Console, verify her number first (Console >
   Phone Numbers > Verified Caller IDs — Twilio texts it a code).
   An unverified number fails with error 21608.
2. On her laptop, in `build/backend/.env` (never committed), set:
   ```
   SMS_PROVIDER=twilio
   SMS_TEST_MODE=false
   TWILIO_ACCOUNT_SID=AC...   (from the Console, starts with AC)
   TWILIO_AUTH_TOKEN=...      (from the Console, treat like a password)
   TWILIO_FROM_NUMBER=+1...   (her Twilio number, E.164)
   ALERT_SMS_RECIPIENTS=+91...  (her own verified number only, E.164)
   ```
3. From `build/backend`, with the project venv active, run
   the same direct `send_sms` one-test as for MSG91 above
   (the provider comes from `SMS_PROVIDER=twilio` in `.env`).
   Replace `+91...` with her own verified number. Expect one
   outbox record with status `sent` and a `provider_msg_id`
   starting `SM`, and one SMS arriving on her phone starting
   `TEST ALERT URGENT:`.
4. If it fails: read the record's `note`. Error 21608 means the
   number is not verified — verify it in the Console and retry.
   Error 21211 means the number is not valid E.164. After 3
   failed attempts the message falls back to email (see
   `docs/ALERTS.md`).
5. Immediately set `SMS_TEST_MODE=true` again in `.env` until
   DLT approval exists and live sending is approved. A trial
   SMS is a test of the plumbing, not approval to send live alerts.

## What is still needed to send a real alert

Nothing else is missing in code — every alert path is wired
(see `docs/ALERTS.md`, "Alert paths — audit"). Only these four
things are still needed from Vaishnavi:

1. **Gmail App Password in `.env` as `SMTP_PASSWORD`.** A Gmail
   login for `vaishnavia229@gmail.com` is saved in the Secure
   Vault, but it cannot be read back — she must put the
   16-character App Password into `.env` on her laptop /
   Render herself (never in chat, never in the repo).
2. **MSG91 auth key + sender ID + DLT template IDs + credits**,
   or the Gupshup equivalent.
3. **Her go-ahead for ONE test** — one email + one SMS to her
   own mail (`vaishnavia229@gmail.com`) and her own number
   (`+919182986020`) only — then test mode back on immediately.
   The one-test procedure is in `docs/EMAIL-SETUP.md` and in
   "The ONE real test" below.
4. **Run migration 011 on every database before deploying**
   (`python db/migrate.py` — adds `users.email_opt_out`).
   Without it, login and the recipient lookup fail on the
   missing column.
