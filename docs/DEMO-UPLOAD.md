# DEMO upload pack — show the working end to end, without touching live data

**Read this first, out loud, before the demo:** everything in this pack is
**TEST / DEMO data. It is not real 2026 data.** The four districts' "surge"
was made up to show the pipeline — upload → alert → bed surge — working.
It must be **deleted before any real use** (see Cleanup below). Never show
these numbers as if they were real cases.

## What the pack is

| File | What it is |
|---|---|
| `data/demo_upload_4_districts.csv` (also copied in `docs/demo/`) | 16 TEST rows: 4 districts × 4 Mondays, Dengue, `is_test=true`. MD5 `ef36951c01f50c49463e814e84b157d4`. The `data/` copy is git-ignored (like the real data file), so the committed copy is the one in `docs/demo/` — the seed script uses `data/` if present, else `docs/demo/`. |
| `scripts/demo_seed_4_districts.py` | Loads the CSV, files TEST clinic reports, raises the TEST case alerts, files the TEST bed reports (which fire the bed alerts automatically), and prints the TEST SMS/email word for word. |
| `scripts/demo_cleanup_4_districts.py` | Deletes every demo row. Live rows are never touched. |
| `build/backend/tests/test_demo_seed.py` | 5 tests for the demo numbers and bed rules (no DB, no SMS). |
| This doc | The walkthrough, the honest limits, and the bed-count issue. |

## The demo surge — exact numbers

Demo weeks are Mondays in Dec 2026 (none in the future on 27 Dec 2026):
30 Nov, 7 Dec, 14 Dec, 21 Dec 2026. Deaths 0 in every row.

| District, State | 30 Nov | 7 Dec | 14 Dec | 21 Dec | Prior-3-week mean | Alert threshold (2× mean) | Latest vs threshold |
|---|---|---|---|---|---|---|---|
| Pune, Maharashtra | 10 | 12 | 68 | **78** | 30.0 | 60.0 | fires, Urgent (also ≥ 50) |
| Nagpur, Maharashtra | 8 | 10 | 58 | **66** | 25.3 | 50.7 | fires, Urgent (also ≥ 50) |
| Adilabad, Telangana | 9 | 11 | 62 | **70** | 27.3 | 54.7 | fires, Urgent (also ≥ 50) |
| Rangareddy, Telangana | 8 | 9 | 55 | **64** | 24.0 | 48.0 | fires, Urgent (also ≥ 50) |

Total demo cases: 598. The alert rule is the project's own observed-surge
rule: latest week above 2× the prior average, plus the clinic fixed Urgent
count of 50 (see `docs/ALERTS.md` and `build/backend/alerts_engine.py`).
The reason the prior average uses **3** weeks, not 4, is that the demo file
only has 3 earlier weeks — the alert reason says so in plain words.

## Demo vs real — side by side (say this to the guide)

Real data is `data/epiclim_clean.csv`, 8,984 rows, 2009–2022, newest case
13 Jun 2022. The demo does not change any of it.

| District | Real Dengue in the file (2009–2022) | Real last Dengue week | Demo (Dec 2026, TEST) |
|---|---|---|---|
| Pune, Maharashtra | 27 reports, 596 cases | 16 May 2022 | 168 cases over 4 demo weeks, latest 78 |
| Nagpur, Maharashtra | 16 reports, 879 cases | 19 Jul 2021 | 142 cases over 4 demo weeks, latest 66 |
| Adilabad, Telangana | **0 Dengue rows** — Adilabad has only 18 Acute Diarrhoeal Disease reports (585 cases, last 8 Jun 2020) | no Dengue week at all | 152 cases over 4 demo weeks, latest 70 |
| Rangareddy, Telangana | **0 Dengue rows** — Rangareddy has only 2 ADD reports (269 cases, last 29 Oct 2018; a second spelling, RangaReddy, has 2 more, 147 cases, last 29 Jul 2013) | no Dengue week at all | 136 cases over 4 demo weeks, latest 64 |

Telangana has only 47 Dengue rows in the whole file, in 13 other districts
(Mahabubnagar, Khammam, Nalgonda, …) — Adilabad and Rangareddy never reported
Dengue in this file. So for those two districts the demo surge is purely
illustrative: there is no real Dengue baseline to compare it with, and the
alert fires on the fixed Urgent count (≥ 50) plus the demo-only average.
**Do not present the Adilabad/Rangareddy demo as "Dengue rising from a real
baseline" — there is none.**

## The bed-count issue — what is real, what is not, what the demo does

**The issue:** the district panel says "No hospital has reported free beds
for this district" because no hospital has ever reported free beds. There is
no public live feed of free beds, and no public district-level bed dataset.

**What is real:**
- Health Dynamics of India, 433 rows in `hospital_infrastructure`: state
  totals only. Maharashtra **73,466** beds (2024-25, as on 31 Mar 2025),
  Telangana **29,063**, India **10,31,914**. A state total is **never split
  across districts** — splitting it would be invented data.
- Free beds are **hospital-reported only**, with a timestamp. Nothing is
  assumed from a hospitalisation percentage.

**What the demo does instead (TEST only):** one fictional hospital per
district, with free beds falling over 3 reports (25, 26, 27 Dec 2026):

| DEMO hospital (fictional) | Total beds | 25 Dec | 26 Dec | 27 Dec | Alerts fired |
|---|---|---|---|---|---|
| DEMO Test Hospital Pune, Pune | 100 | 40 free (40%) | 15 free (15%) — **Warning**, fell 62.5% (> 50% drop) | 8 free (8%) — **Urgent**, below 10% | Warning 26 Dec, Urgent 27 Dec |
| DEMO Test Hospital Nagpur, Nagpur | 80 | 32 free (40%) | 14 free (17.5%) — **Warning**, fell 56.2% | 6 free (7.5%) — **Urgent**, below 10% | Warning 26 Dec, Urgent 27 Dec |
| DEMO Test Hospital Adilabad, Adilabad | 80 | 28 free (35%) | 11 free (13.8%) — **Warning**, fell 60.7% | 5 free (6.2%) — **Urgent**, below 10% | Warning 26 Dec, Urgent 27 Dec |
| DEMO Test Hospital Rangareddy, Rangareddy | 100 | 42 free (42%) | 16 free (16%) — **Warning**, fell 61.9% | 9 free (9%) — **Urgent**, below 10% | Warning 26 Dec, Urgent 27 Dec |

Bed rules (`alerts_engine.evaluate_bed_trigger`, migration 009): free beds
below 10% of total → Urgent (SMS + email); a drop of more than 50% since the
previous report for the same hospital → Warning (email only). If both fire,
the level is Urgent.

**What a real pilot needs:** hospitals reporting free beds every day through
the Report screen / `POST /api/v2/bed-reports`. Until a hospital reports,
the honest answer stays "no hospital has reported free beds" — the demo
hospitals do not fix that, they only show what happens *when* a hospital
reports a falling count.

## Walkthrough — control room, step by step (tested live 27 Dec 2026)

Setup used for the test run (fresh sandbox Postgres 16, demo database):
migrations applied, real data loaded (8,984 rows, MD5
`0e89a886ad162a9a136ad761259dbbe4`), hospital infrastructure loaded
(433 rows). Backend + frontend run locally; nothing on Render was touched.

### (a) Before — normal, no alert

- Live rows: 8,984. TEST rows: 0. Bed reports: 0. Alerts: 0.
- `GET /trend?state=Maharashtra&disease=Dengue&weeks=1` → 10,548 cases.
- Home (shot 135): full India map with risk colours for the real week
  13 Jun 2022, AES cluster feed, "About this data — in plain words" strip.
  *What it means: the map is the whole country at a glance. Next: upload
  the demo file from Admin.*

### (b) Upload the demo file — the control-room path

The Admin screen's "Import weekly data" card calls `POST /ingest` **with
no TEST toggle** — an upload from that card would go in as LIVE data.
That is a gap: do not use the Admin card for the demo. Use the API with
`?is_test=true` instead (a TEST toggle on the Admin card is still to do):

```
curl -X POST "http://127.0.0.1:8000/ingest?is_test=true" \
  -H "Authorization: Bearer <admin token>" \
  -F "file=@data/demo_upload_4_districts.csv;type=text/csv"
```

Verified response (27 Dec 2026):

```json
{"rows_added": 16, "rows_rejected": [],
 "new_latest_date": "2022-06-13",
 "states": ["Maharashtra", "Telangana"],
 "districts": ["Adilabad", "Nagpur", "Pune", "Rangareddy"],
 "database_mode": "postgres", "stored_in": "disease_reports table (Postgres)",
 "note": "TEST upload: is_test=true, excluded from live views and alerts."}
```

Live rows stay 8,984; `GET /trend` still returns 10,548 — the demo rows
are invisible to every live view by design.

### (c) Alert fires — the honest mechanism, stated plainly

TEST weekly rows are deliberately excluded from the live alert check, so
uploading the file alone cannot fire a live alert — that is the safety rule
that keeps demo data out of real alerts. The demo alert is therefore raised
by the seed script, from the same demo numbers, through the same
`alerts_engine.upsert_alert` code path the clinic alerts use, and is always
labelled TEST. The bed alerts below ARE fired automatically by the
bed-report trigger — the same `evaluate_bed_trigger` the
`POST /api/v2/bed-reports` router runs (verified via HTTP in step (e)).

```
DATABASE_URL=postgresql://epidemic:***@localhost:5432/epidemic_tracker \
  python3 scripts/demo_seed_4_districts.py
```

Verified output (27 Dec 2026, second run identical — nothing duplicated):

- 4 TEST clinic reports filed (Pune 78, Nagpur 66, Adilabad 70,
  Rangareddy 64 cases, 2026-12-21, facility "DEMO Test PHC …").
- 4 TEST Urgent case alerts (ids 21–24 in the test run), one per district.
- 12 TEST bed reports, 8 bed alerts (4 Warning + 4 Urgent).
- Summary: live rows 8,984 (unchanged), TEST disease rows 16, TEST bed
  rows 12, open TEST alerts 12.

Verbatim case-alert reason (Pune):

> TEST: Dengue in Pune, Maharashtra, reached 78 cases in the week of
> 2026-12-21, above the threshold of 60.0 (2x the prior-3-week demo
> average of 30.0: 10, 12, 68 cases) and above the fixed Urgent count
> of 50. DEMO data only — not real 2026 cases.

Verbatim bed-alert reasons (Pune):

> TEST: Free beds at DEMO Test Hospital Pune, Pune, Maharashtra fell
> from 40 to 15 — a drop of 62.5% since the previous report
> (2026-12-25 09:00), more than the 50% drop threshold. Reported
> 2026-12-26T09:00; 15 free of 100 total beds (15.0%). TEST data only.
>
> TEST: Only 8 free beds of 100 total beds (8.0%) at DEMO Test
> Hospital Pune, Pune, Maharashtra, reported 2026-12-27T09:00 — below
> the 10% low-beds threshold. TEST data only.

Verbatim TEST SMS (Pune case alert, logged only — nothing sent):

> TEST ALERT URGENT: Dengue surge in Pune, week of 2026-12-21. 78 cases,
> above the alert level of 60.0. This is TEST data, not a real outbreak.
> Check the tracker dashboard immediately.

Verbatim TEST SMS (Pune bed alert, logged only):

> TEST ALERT URGENT: Only 8 free beds of 100 at DEMO Test Hospital
> Pune, Pune, reported 2026-12-27T09:00. Free beds 8.0% — below the
> 10.0% low-beds threshold. This is TEST data, not a real shortage.
> Check the tracker dashboard immediately.

Verbatim TEST email subjects (logged only):

> TEST ALERT — Urgent: Dengue in Pune, Maharashtra (week of 2026-12-21)
>
> TEST ALERT — Urgent: Beds at DEMO Test Hospital Pune, Pune,
> Maharashtra (8 free of 100, reported 2026-12-27)

**About "the alert should be sent":** in the live system the bed-alert
router sends SMS + email only to *configured recipients* — this test
database had none, so the router logged "No alert recipients configured
for this state/district — nothing sent." The seed script renders the exact
messages above to one fictional recipient (`demo-officer@example.test` /
`+919999999999`) in TEST MODE, so the guide sees the exact wording that
would go out. No real SMS or email was sent at any point. To send for real
you need MSG91/Twilio + DLT approval and real recipients — see
`build/backend/SMS-SETUP.md`.

### (d) Acknowledge the alert

Signed in as admin, Alerts screen → Pune Dengue Urgent → Acknowledge
(shot 136 shows the alert list; the acknowledge call was verified via API:
`POST /alerts/v2/21/acknowledge` → status `acknowledged`). The action is
saved on the server, not on the device. Close works the same way.

**To see the TEST alerts in the UI you must sign in.** Logged out, the
Alerts screen falls back to the legacy `/alerts` feed (empty here) and says
"v2 feed not live yet", and the Home feed says "No alerts for Dengue right
now". The v2 feed (`GET /alerts/v2`) lists TEST alerts — it needs a login.
That logged-out fallback is a known gap, not a demo failure.

### (e) Bed surge — filed through the real HTTP path

All 12 bed reports were also filed through `POST /api/v2/bed-reports`
with an admin JWT (verified 27 Dec 2026). The router fired the alerts
itself — first report per hospital: no alert; second: Warning; third:
Urgent. The seed script's bed step re-uses the same trigger function and
finds the same alerts already open (created=False on re-run).

Shot 138 (Pune district panel, TEST view ticked): "DEMO Test Hospital
Pune — TEST — 8 free of 100, Reported 27 Dec 2026", above the real state
card "73,466 beds in Maharashtra" (Health Dynamics of India 2024-25).
Shot 140 (Alerts, Beds filter): the 8 bed alerts with their full TEST
reasons. The disease filter defaults to Dengue — change it to Beds to
see the bed alerts.

### (f) After — delete the demo, live data back

```
DATABASE_URL=postgresql://epidemic:***@localhost:5432/epidemic_tracker \
  python3 scripts/demo_cleanup_4_districts.py
```

Verified (27 Dec 2026): deleted 54 rows — 12 TEST alerts, 12 TEST bed
reports, 4 TEST clinic reports, 8 DEMO facilities, 16 TEST disease rows,
1 load_runs row, 1 sources row. The 8 facilities were from the pre-fix
seed (an older version duplicated facilities on re-run — fixed in the
current script, which creates exactly 4; with the fixed script cleanup
deletes 50 rows). Live rows before and after: **8,984**. TEST rows left:
**0** disease, **0** beds, **0** alerts.

Exact SQL (same as the cleanup script, for the control room to run by hand):

```sql
DELETE FROM alerts_v2 WHERE is_test=TRUE AND source IN ('demo_upload','bed_report')
  AND district_name IN ('Pune','Nagpur','Adilabad','Rangareddy');
DELETE FROM alerts_v2 WHERE is_test=TRUE AND disease='Beds'
  AND hospital_name LIKE 'DEMO Test Hospital%';
DELETE FROM bed_reports WHERE is_test=TRUE AND hospital_name LIKE 'DEMO Test Hospital%';
DELETE FROM clinic_reports WHERE is_test=TRUE AND facility_id IN
  (SELECT id FROM facilities WHERE name LIKE 'DEMO Test PHC%');
DELETE FROM facilities WHERE name LIKE 'DEMO Test PHC%'
  AND NOT EXISTS (SELECT 1 FROM clinic_reports WHERE facility_id = facilities.id AND is_test=FALSE);
DELETE FROM disease_reports WHERE is_test=TRUE;
-- then re-check: SELECT count(*) FROM disease_reports WHERE is_test=FALSE;  -- must be 8,984
```

Note: the cleanup deletes **all** `is_test=TRUE` disease rows, not only the
demo file's — that is the safe default for a demo database, but do not run
it on a database holding other TEST rows you want to keep.

## Screenshots (shots 135–140, `docs/screenshots/`)

| Shot | What it shows | What it means | Next step |
|---|---|---|---|
| 135 `135-demo-home-desktop.png` | Home, whole India with risk colours (real week 13 Jun 2022), AES feed, plain-words strip | The map is the whole country at a glance; colours are the real 2022 risk | Upload the demo file from Admin (via API, see (b)) |
| 136 `136-demo-alerts-desktop.png` | Alerts, signed in: TEST Urgent case alerts for Rangareddy, Adilabad, Nagpur (Pune below), with full reasons and Acknowledge / Investigate / False alarm / Close | The demo surge fired real alerts, labelled TEST | Acknowledge one, then close it |
| 137 `137-demo-admin-desktop.png` | Admin: Import weekly data card, data freshness (data ends 16 May 2022, live feed not available) | This is the control room; the import card is here — but it has no TEST toggle yet | Use `POST /ingest?is_test=true` for demo uploads |
| 138 `138-demo-district-panel-pune.png` | Pune panel: Watch, state beds 73,466 (real), DEMO Test Hospital Pune TEST 8 free of 100 | State beds are real totals; free beds are the demo hospital's TEST count | Tick "Show TEST bed reports" to see demo beds |
| 139 `139-demo-home-phone.png` | Home at 360px: whole India, wrapped nav | The map works on a phone too | Same demo, on a phone |
| 140 `140-demo-alerts-beds.png` | Alerts, Beds filter: Urgent + Warning bed alerts with full TEST reasons | Falling free beds fire alerts automatically | Change the disease filter back to Dengue for case alerts |

Known display quirks, not hidden: on the Alerts screen each case alert
also shows a small grey line "0 cases vs threshold 48" — that line reads a
different count field and is wrong for demo alerts (the real numbers are in
the reason above it). The logged-out Home/Alerts feeds do not show TEST
alerts (see (d)). The demo surge does **not** appear on the map or the
district trend chart — those read only live rows, so they stay on real
2009–2022 data. That is by design: the demo is visible where alerts live,
not where real data lives.

## Gaps this demo exposes (to fix, not to hide)

1. **Admin import has no TEST toggle.** `POST /ingest` defaults to
   `is_test=false`, and the Admin card does not pass the flag. A
   control-room user uploading a demo file from the UI today would pollute
   live data. Add a "TEST upload" checkbox to the Admin import card that
   passes `?is_test=true`.
2. **Logged-out feeds hide TEST alerts.** Home and Alerts fall back to the
   legacy `/alerts` feed when logged out. For a demo, sign in first.
3. **No alert recipients configured.** The router sends nothing when no
   recipients exist for the state/district — correct behaviour, but the
   demo must say so (the seed script shows the message text instead).
4. **No district-level bed data exists publicly.** The demo hospitals are
   fictional; a real pilot needs hospitals reporting daily.
5. **Facilities table has no unique constraint on name.** The seed script
   now selects-before-insert, but the underlying table still allows
   duplicate facility names — a re-run of an older script version created
   8 DEMO facilities instead of 4 (all deleted by cleanup).

## Tests

`build/backend/tests/test_demo_seed.py` — 5 tests, all passing, plus the
existing suites (27 Dec 2026):

```
117 passed in 16.06s
  (test_demo_seed 5 + test_alerts 28 + test_bed_alerts 25
   + test_title_features 5 + test_twilio 24 + test_hardening 30)
```

Live end-to-end (fresh Postgres 16, demo database): seed run twice —
second run created nothing new (loader "Already loaded", clinic reports
"already present", alerts created=False); cleanup returned live rows to
exactly 8,984 with 0 TEST rows left.
