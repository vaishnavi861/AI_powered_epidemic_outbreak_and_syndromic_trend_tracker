# Telegram alerts — setup guide (FREE phone channel)

Telegram is the **default phone channel** for alerts (Dec 2026).
It replaces MSG91 as the default because it is free: no
per-message charge, no TRAI DLT, no sender ID, no template
approval, no credits to buy. MSG91 / Gupshup / Twilio stay in
the code as an optional paid fallback — they are used only when
no Telegram bot token is configured (see
`build/backend/alert_notify.py`). Email is free too (Gmail
SMTP) and is sent for every alert either way.

**Status: built, tested in TEST MODE only. No real Telegram
message has been sent, and none can be sent from this build as
delivered — no bot token exists yet.**

## What you need

| Item | Where it comes from |
|---|---|
| A Telegram account (the app on her phone) | Telegram, free |
| A bot, made with @BotFather | In Telegram, free, 2 minutes |
| `TELEGRAM_BOT_TOKEN` | @BotFather gives it when the bot is made |
| `TELEGRAM_CHAT_IDS` | Her own chat id (a number). One chat only for the demo |

No other credentials are needed. There is no password in this
project for Telegram — the bot token is the only secret, and it
lives only in `.env`. Never paste it in chat, a screenshot or
the repo. If it is ever pasted somewhere public, revoke it with
@BotFather (`/revoke`) and make a new one.

## Step 1 — Make the bot (2 minutes, on her phone)

1. Open Telegram, search for **@BotFather** (the official bot,
   blue tick), press Start.
2. Send `/newbot`.
3. BotFather asks for a display name — send e.g.
   `Epidemic Tracker Alerts`.
4. BotFather asks for a username — it must end in `bot`, e.g.
   `epidemic_tracker_alerts_bot`. If it is taken, try another.
5. BotFather replies with the token — a long string like
   `123456789:AAE...`. **Copy it. That is `TELEGRAM_BOT_TOKEN`.**

## Step 2 — Start the bot and get her chat id

A bot cannot message someone who never started it — Telegram
blocks that, by design. So:

1. Open the new bot in Telegram (tap its name in BotFather's
   reply, or search its username) and press **Start** (or send
   `/start`).
2. Send any message to the bot, e.g. `hello`.
3. Find the chat id — either way works:
   - **Easiest:** search for **@userinfobot**, press Start — it
     replies with your id, e.g. `Id: 123456789`. That number is
     the chat id.
   - **Or in a browser:** open
     `https://api.telegram.org/bot<TOKEN>/getUpdates`
     (paste the token in place of `<TOKEN>`), find
     `"chat":{"id":123456789...}` in the reply — that `id` is
     the chat id.
4. A chat id is a **number** (e.g. `123456789`) — not a phone
   number and not a username. A phone number in
   `TELEGRAM_CHAT_IDS` is skipped, never sent.

For a pilot, each officer does the same two steps (start the
bot, give their chat id) and their chat id goes in
`TELEGRAM_CHAT_IDS`, comma-separated, or in the
`alert_recipients` table (`telegram_chat_id`, migration 012).

## Step 3 — Put it in `.env`

In the repo-root `.env` (never in chat, never in the repo):

```
TELEGRAM_TEST_MODE=true
TELEGRAM_BOT_TOKEN=<paste the token from @BotFather>
TELEGRAM_CHAT_IDS=<her chat id, e.g. 123456789>
```

One chat only for the demo — her own. More chats only when the
pilot is approved. Restart the backend after editing `.env` so
it re-reads the values.

## How Telegram sending works

- **Test mode (default, `TELEGRAM_TEST_MODE=true`):** every
  message is written to the outbox with status `test-logged`
  and **nothing is sent** — whatever the alert, whatever the
  credentials. A TEST alert (`is_test=True`) is always
  test-logged, even in live mode: test data can never trigger
  a real message through the alert path.
- **Live mode (`TELEGRAM_TEST_MODE=false` + token):** the
  message is sent via POST
  `https://api.telegram.org/bot<TOKEN>/sendMessage`, plain text
  only (no parse_mode, so a `*` or `_` in a district name can
  never break it). The text is the **same rendered template
  text the SMS would have carried** (see
  `build/backend/sms_provider.py` `REGISTERED_TEMPLATES`) —
  same alert, same words, free channel.
- **Urgent only:** Telegram goes out for Urgent alerts only.
  Warning / Watch get email + dashboard, same as SMS had.
- **Retries:** a live send is tried **up to 3 times**
  (backoff 1s, 5s, 15s); after the 3rd failure the outbox
  record says so in plain language and the alert itself is
  still saved. Email is the fallback in practice — the alert
  email is sent for every alert whether Telegram succeeded
  or not.
- **Limits:** max 5 Telegram messages/day per recipient
  (same as SMS). There is **no money cap** — Telegram is
  free — so no daily Rs cap applies.
- **Fail fast:** `TELEGRAM_TEST_MODE=false` with no token
  does **not** silently log test mode — it stays in test mode
  by design (a missing token can never live-send), and the
  outbox record says the token is missing.
- **Outbox statuses:** `queued` / `sent` / `delivered` /
  `failed` / `test-logged`, channel `telegram`. The dashboard
  must render them honestly: `test-logged` means logged only,
  nothing sent.

## Troubleshooting — the errors Telegram actually gives

| What the outbox record says | What it means, what to do |
|---|---|
| `Telegram error 401: the bot token is wrong or revoked` | Copy the token again from @BotFather and paste it into `.env` as `TELEGRAM_BOT_TOKEN`. |
| `Telegram error 403: the bot is blocked, or the person never started the bot` | Open the bot in Telegram and press Start (`/start`), then try again. |
| `Telegram error 400: bad chat id` | The chat id is a number — check `TELEGRAM_CHAT_IDS` in `.env`, and that the person started the bot. |
| `Telegram error 429: sending too fast` | Telegram rate-limited the bot. Wait a minute — the retry will send it. |
| `Telegram not configured: missing TELEGRAM_BOT_TOKEN` | `TELEGRAM_TEST_MODE` was set to `false` but no token is set. Fill in the token from step 1. |
| `Network error calling Telegram` | No internet, or api.telegram.org unreachable. Check the connection and try again. |

## The ONE real test — only with her go-ahead, to her own Telegram only

Do NOT run this until Vaishnavi says go. One Telegram message
+ one email, to her own accounts only, never to an unconsented
chat.

**Important — why this test does not go through the alert path:**
a TEST alert can never trigger a real message through
`notify_alert` — by design, the alert's `is_test=True` forces
`test-logged`, even in live mode. That is what keeps demo data
safe. So the one real test calls the provider **directly**,
with `is_test=False`, using the TEST-labelled message text
(starting `TEST ALERT URGENT:`) — the message itself is still
labelled TEST, only the *send* is real.

1. In `.env`, set `TELEGRAM_TEST_MODE=false`, with her chat id
   as the **only** entry in `TELEGRAM_CHAT_IDS`. (Email:
   `EMAIL_TEST_MODE=false` — see `docs/EMAIL-SETUP.md`.)
2. From `build/backend`, with the project venv active:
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
   If it fails, read the record's `note` — 401 means a bad
   token, 403 means she never pressed Start on the bot, 400
   means a bad chat id (see Troubleshooting above).
3. **Immediately set `TELEGRAM_TEST_MODE=true` again in
   `.env`** until live sending is approved. A test send is a
   test of the plumbing, not approval to send live alerts.

## What is still needed to send a real alert

Nothing else is missing in code — every alert path is wired
(see `docs/ALERTS.md`, "Alert paths — audit"). Only these
things are still needed from Vaishnavi:

1. **Gmail App Password in `.env` as `SMTP_PASSWORD`** (email
   side — see `docs/EMAIL-SETUP.md`).
2. **Telegram bot token + her chat id in `.env`** (steps 1–3
   above). Free — no MSG91, no credits, no DLT.
3. **Her go-ahead for ONE test** — one email + one Telegram
   message to her own accounts only, using the procedure
   above — then test mode back on immediately.
4. **Run migrations 011 and 012 on every database before
   deploying** (`python db/migrate.py` — 011 adds
   `users.email_opt_out`, 012 adds
   `alert_recipients.telegram_chat_id` and widens the outbox
   channel check to include `telegram`).
