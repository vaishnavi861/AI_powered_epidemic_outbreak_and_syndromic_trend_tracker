# Fresh state-wise data layer (30 Dec 2026)

User asked: can Kaggle / other sites give fresh this-year data to
predict outbreaks, and use hospital data correctly? Then: "ok atleast
do for state wise then other feature" and "dont ruin present one
district wise just add new tab for this".

## Kaggle check (30 Dec 2026)

- Kaggle district disease + weather dataset: Andhra Pradesh only,
  monthly, **2018-2019** only. Not fresh, not all-India, not weekly.
- Kaggle hospital beds statewise: updated **2020**, "various
  sources"; another Kaggle beds set is July **2018** data. Both are
  older than Health Dynamics of India 2024-25 already in the project,
  so Kaggle beds would make the project less correct, not more.
- Synthetic / practice health sets on Kaggle were rejected: never
  used for health-authority alerts or shown as real data.
- Conclusion: no public fresh district-weekly case file exists on
  Kaggle. District weekly forecast still needs an IHIP export
  (see docs/2026-DATA-CHECK.md, docs/GET-2026-PREDICTION.md).

## What was added — new "State Trend" tab only

District-wise Dashboard / Map / forecast screens, data and flow are
unchanged. The fresh layer lives in a separate nav tab.

- **Source:** NCVBDC "Dengue Situation in India" (MoHFW),
  https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715
  verified 30 Dec 2026 (page crawl 5 Dec 2026).
- **Data:** state annual dengue cases/deaths 2021-2026, 37 states/UTs.
  2026 is **provisional till 28 Feb 2026**: India 6,927 cases /
  10 deaths. India totals: 2021 193,245; 2022 233,251; 2023 289,235;
  2024 233,519; 2025 121,824. State rows sum exactly to the page's
  Total row every year (test-checked).
- West Bengal 2025-2026 and Ladakh are blank on the source page:
  stored/shown as **Not reported**, never zero.
- **Files:** `data/state_dengue_ncvbdc.csv` and identical
  `build/backend/data/state_dengue_ncvbdc.csv` (the Render backend
  image copies only `build/backend/`), loader
  `build/backend/state_dengue.py`, endpoint
  `GET /api/v2/state-dengue`, screen
  `build/frontend/src/screens/StateTrend.tsx`.
- **Honesty rule:** state annual data is never mixed into the
  district weekly case series (EpiClim, newest 13 Jun 2022) and
  never feeds the district forecast model. Screen line: "State
  annual data. District weekly forecast still needs IHIP export."

## Hospital data, correctly

- Health Dynamics of India 2024-25, as on 31 Mar 2025: India
  **10,31,914** beds, Maharashtra **73,466**, Telangana **29,063**,
  with PHC / CHC / SDH / DH / medical-college breakdown from the
  loaded HDI table. State totals only; district beds are not
  publicly available; free beds are hospital-reported only.
- **All-India fix:** there is no "All India" row in
  `hospital_infrastructure` (state rows only), so India totals
  returned null on Render. `database.infrastructure("All India")`
  now sums the state rows already loaded — **no re-load needed** on
  Render; deploy backend and `GET /api/v2/infrastructure` (no state)
  returns the India total. ICU national row excluded from the sum
  to avoid double-counting.
- Alerts unchanged: test mode, no real message sent.

## Admin TEST Telegram button (30 Dec 2026)

User approved one TEST Telegram to herself. Token/chat id live only
in Render env; `TELEGRAM_TEST_MODE=true` stays. By design TEST
alerts never live-send through `notify_alert`, so a proper feature
was added: Admin screen button **"Send TEST Telegram to me"** ->
`POST /api/v2/admin/test-telegram`, gated by the existing admin JWT
dependency (`require_role("admin")`). It calls
`telegram_provider.send_admin_test_telegram`, which sends
TEST-labelled text via `send_telegram(..., is_test=False,
explicit_admin_test=True)` to `TELEGRAM_CHAT_IDS` recipients only,
rate-limited (5/day/recipient), outbox-recorded, masked recipients,
no token/chat id in UI, logs or response. This explicit admin click
is the **only** bypass of test mode; all alerts remain test-logged.
Nothing was sent during build/test (mocked provider in
`tests/test_admin_test_telegram.py`). After deploy, the user signs
in as admin and clicks it once herself.
