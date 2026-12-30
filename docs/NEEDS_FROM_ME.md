# Needs from me (Vaishnavi) — epidemic tracker, Stage 0

These are things only you can do. Nothing here is done by Muse
until you do your step. Each item says exactly what to do, where,
and what to send back.

## 1. Telegram bot + chat id (alerts on her phone — FREE)

**Dec 2026: Telegram is now the phone channel, not SMS.**
SMS (MSG91, ~Rs 0.15/message + DLT approval) is only a paid
fallback. Telegram Bot API is free — no per-message charge, no
DLT, no credits.

Why: the backend can send alert messages, but it is in test
mode — it only records them in the outbox and sends nothing.
Real phone alerts need a Telegram bot.

**What you do now (only this — nothing to code):** in Telegram,
search @BotFather, send `/newbot`, copy the token it gives.
Open the new bot and press Start (`/start`). Get your chat id
from @userinfobot (or from `getUpdates`). Then, in `.env`
(repo root), fill in ONLY these lines:
`TELEGRAM_TEST_MODE=true`, `TELEGRAM_BOT_TOKEN=...`,
`TELEGRAM_CHAT_IDS=<your chat id>`. Leave
`TELEGRAM_TEST_MODE=true` until you have tested one alert to
your own Telegram. Full steps: `docs/TELEGRAM-SETUP.md`.
Tell Muse: "Telegram is set up" (do NOT paste the token in
chat) — Muse will then run a test alert to your own Telegram
only.

Until then: alerts work as outbox records, not messages.
SMS setup (optional, paid) is in section 6 below and in
`build/backend/SMS-SETUP.md`.

## 2. Email sending account (alerts by email)

Why: the alert email draft exists, but there is no sending account
configured in the product. Gmail is connected to Muse, but the
backend does not send mail through it.

Steps:
1. Decide which mailbox sends the alerts: your Gmail
   (vaishnavia229@gmail.com) or a project mailbox.
2. If Gmail: create an App Password — Google Account → Security →
   2-Step Verification → App passwords → generate one for "Mail".
   (A normal Gmail password will NOT work.)
3. On your laptop, in `.env` (repo root), fill in ONLY these lines:
   `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USER=...`,
   `SMTP_PASSWORD=...` (the App Password), `ALERT_EMAIL_FROM=...`,
   `ALERT_EMAIL_TO=...`. Leave `EMAIL_TEST_MODE=true` until you
   have tested one alert. Every line is explained in `.env.example`.
   Do NOT paste the App Password in chat and do NOT commit `.env`.
4. Tell Muse: "email is set up" — Muse will send one test alert to
   vaishnavia229@gmail.com and you confirm it arrived.

Until then: no alert email is sent by the product.

## 3. Hosting and domain (so health officers can open it)

Why: the whole stack runs on your laptop (`localhost`). Nobody
else can open it until it is hosted somewhere with a name.

Steps:
1. Pick a host: the simplest real option is a small cloud VM
   (e.g. DigitalOcean Droplet / AWS Lightsail / Hetzner, ~$5/month)
   or the college server, if the HOD offers one.
2. On the host: install Python 3.11+, Node 20+ and PostgreSQL 16
   (apt — no Docker needed), copy the repo, copy
   `data/epiclim_clean.csv` into `data/`, create `.env` with a
   real `POSTGRES_PASSWORD` and a long random `JWT_SECRET`, then
   run `./setup_native.sh` and `./start_native.sh`. (Docker is
   still an option: `docker compose up --build` instead.)
3. Buy / pick a domain name (e.g. from Namecheap / GoDaddy /
   Cloudflare Registrar) and point its A record at the host's IP.
4. Put a reverse proxy with HTTPS in front (Caddy is the simplest:
   one `Caddyfile`, automatic certificates). Do NOT expose port
   5432 (Postgres) or 8000 (backend) to the internet — only 443.
5. Tell Muse the domain — Muse will check the dashboard opens
   over HTTPS and that the database port is not reachable.

Until then: demo it from your laptop only, on a screen share or
in the room. Do NOT share the laptop's IP or open ports.

## 4. Pilot clinic / health-officer contacts

Why: the product is built for real health authorities, but no
pilot user exists yet. A pilot needs named people, not "someone
at the PHC".

Steps:
1. Ask HOD sir who to approach first — a district surveillance
   officer (IDSP), a PHC medical officer, or a college-affiliated
   clinic. Get a name and a phone number, not just a department.
2. Get their permission to (a) show them the dashboard, (b) send
   them ONE test alert, and (c) ask them what they would actually
   do with it. Write down what they say.
3. Give Muse: the person's name, role, and district — Muse will
   add them as the pilot contact and prepare the one-page demo
   script for that visit.
4. Do NOT send real alerts to real officers until step 2 is done
   and the data is confirmed live — a wrong alert to a real officer
   is worse than no alert.

## 5. Temp / preci / LAI aggregation — UNCONFIRMED (do not mix with live weather)

- The EpiClim columns `preci`, `LAI`, `Temp` are recorded as
  UNCONFIRMED for aggregation: Zenodo calls preci "daily
  precipitation in mm", while Kaur et al. describe the same three
  as weekly aggregates. Until the aggregation is confirmed from
  the source scripts, do NOT combine these columns with live
  weather data, and do NOT present them as live weather in the
  dashboard. See `docs/VARIABLES.md` and the header of
  `db/load.py`. No action is needed from you now — this is a
  warning, not a task — but if the guide asks, the honest answer
  is "unconfirmed, so we keep them separate from live weather".

## 6. (Added in the Stages 2–6 build, 25 Dec 2026) SMS provider — MSG91 first

The alert system is built with MSG91 as the first provider (Twilio
optional), per the product brief. The Stage 0 section above says
Twilio — either works, but MSG91 is the one the code tries first.

Steps:
1. Create an MSG91 account at https://msg91.com/ and buy SMS credit.
2. On the MSG91 DLT portal: register your entity, sender ID (6
   characters) and the two alert templates (Warning and Urgent) with
   the EXACT text in `build/backend/sms_provider.py`
   (`REGISTERED_TEMPLATES`) — the code refuses to send any text that
   does not match the approved template character for character.
3. Copy the template IDs MSG91 gives you back into `.env` (repo
   root) — ONLY these lines, nothing in the code:
   `SMS_PROVIDER=msg91`, `MSG91_AUTH_KEY=...`,
   `SMS_SENDER_ID=...`, `MSG91_TEMPLATE_ID_WARNING=...`,
   `MSG91_TEMPLATE_ID_URGENT=...`,
   `ALERT_SMS_RECIPIENTS=+91<officer-1-mobile>,...`.
   **Bed alerts need the same step for their two templates:**
   register the exact `ALERT_BED_URGENT` / `ALERT_BED_WARNING`
   texts from `build/backend/sms_provider.py` and put the ids in
   `MSG91_TEMPLATE_ID_BED_URGENT` /
   `MSG91_TEMPLATE_ID_BED_WARNING`. No new account and no new
   provider — the same MSG91 account and DLT registration cover
   them.
   Do NOT paste the auth key in chat and do NOT commit `.env`.
   To check what is set, run `python3 scripts/check_env.py` — it
   never prints a secret value.
4. Tell Muse "SMS is set up" — Muse will send ONE test alert to your
   own phone only, and show the delivery status.

Until then: SMS stays in test mode (logged, sent to nobody).

## 7. (Added 25 Dec 2026) Current official India district boundary file

Why: the map uses Census 2011-era district shapes (755 features,
from the datta07/INDIAN-SHAPEFILES GeoJSON, MIT licence). Newer
districts may be missing or misnamed, so the map is labelled
"provisional" in the app.

Steps:
1. Ask HOD sir / the district office for the current official
   district boundary file (LGD / Survey of India / state GIS cell),
   or point Muse at the official download link.
2. Muse will swap the file in `build/frontend/public/data/` and
   record its source and date in About the data.

Until then: the map works, but district shapes are 2011-era.
