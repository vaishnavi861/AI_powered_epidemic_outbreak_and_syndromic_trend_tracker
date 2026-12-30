-- 011_users_email_opt_out.sql — Alert emails to ALL health-authority users
-- (Dec 2026, user request: "not only one mail, anyone who joins as
-- health authority role they should get emails").
--
-- What this adds:
-- * `users.email_opt_out` — a user who opts out of alert emails
--   stops getting them. Default FALSE: joining with a
--   health-authority role IS the opt-in for email alerts (the
--   login address is the work address the alert goes to). Opting
--   out never deactivates the account and never stops login.
--
-- What it does NOT add:
-- * No separate recipient list. Alert-email recipients are
--   computed at send time from the users table itself
--   (see build/backend/email_provider.py:
--   resolve_health_authority_email_recipients), so a new user,
--   a role change, a deactivation or an opt-out takes effect on
--   the NEXT alert with no list to maintain and no .env edit.
-- * No change to `consent`: that field still governs SMS/phone
--   contact (see migration 008). Email alerts do not require a
--   separate consent flag — the health-authority role is the
--   opt-in — but they DO respect email_opt_out and active=FALSE.
--
-- Applied by db/migrate.py, in filename order, like the rest.

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS email_opt_out BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_users_email_opt_out
    ON users (email_opt_out);

INSERT INTO schema_migrations (version) VALUES ('011_users_email_opt_out')
ON CONFLICT (version) DO NOTHING;
