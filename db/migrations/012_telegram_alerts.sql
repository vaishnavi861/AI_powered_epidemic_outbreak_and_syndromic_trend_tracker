-- 012 — Telegram alerts (Dec 2026): free phone channel.
--
-- Telegram replaces MSG91 as the default phone channel for
-- alerts (MSG91 costs ~Rs 0.15/SMS; Telegram Bot API is free).
-- Two changes:
--   1. alert_recipients.telegram_chat_id — the Telegram chat id
--      of a recipient (a number, e.g. 123456789 — NOT a phone
--      number, NOT a username). Filled in when a person starts
--      the bot (/start). NULL until then; the env list
--      TELEGRAM_CHAT_IDS is the demo/pilot list, no row needed.
--   2. message_outbox.channel gains 'telegram' — outbox records
--      for Telegram messages use channel='telegram', cost 0.
-- Run with: python db/migrate.py (before deploying this code).

ALTER TABLE IF EXISTS alert_recipients
    ADD COLUMN IF NOT EXISTS telegram_chat_id TEXT;

-- The channel check was created inline in 006, so Postgres
-- named it message_outbox_channel_check. Drop it only if it
-- exists, then re-add it with 'telegram' included.
DO $$
BEGIN
    ALTER TABLE IF EXISTS message_outbox
        DROP CONSTRAINT IF EXISTS message_outbox_channel_check;
EXCEPTION WHEN undefined_object THEN
    NULL;
END $$;

ALTER TABLE IF EXISTS message_outbox
    ADD CONSTRAINT message_outbox_channel_check
    CHECK (channel IN ('sms', 'email', 'telegram'));

INSERT INTO schema_migrations (version) VALUES ('012_telegram_alerts')
ON CONFLICT (version) DO NOTHING;
