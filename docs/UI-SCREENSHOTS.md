# UI Screenshots — Stage 5 Map-First Command Screen

> **27 Dec 2026 — cleanup:** screenshots 01–45 were deleted from the
> repo (old card-grid dashboard and Stage 5 stub-backend shots,
> superseded by the live-backend shots 46 onwards). The text below
> describing them is kept as history; the files are gone. Current
> set: 46–52 native live, 53–65 shadcn, 66–73 3D hero, 74–79 guide
> demo, 81–87 title screens, 90–94 bed alerts, 98–102 full India map.

Screenshots 01–33 are the earlier (Day 5) card-grid dashboard. Screenshots
34–45 are the Stage 5 rebuild: a map-first command screen.

## How these were taken (honest note)

- Browser: Playwright Chromium 161 (headless), installed in the sandbox
  (`npx playwright install chromium`).
- The **real backend was not runnable in the sandbox** (no FastAPI installed)
  and the Stage 5 v2 endpoints do not exist in `build/backend/main.py` yet.
  Screenshots were taken against a **temporary stdlib-only stub server**
  (`/tmp/stub_backend.py`, not part of the project) that implements the
  documented v1 contracts and the Stage 5 v2 contracts, computed from the
  real EpiClim file (`data/epiclim_clean.csv`) — no invented numbers. The
  stub returns 404 for `GET /api/v2/beds` (hospital bed feed not live yet)
  and 503 for `GET /forecast`, so the UI's "not available" states in shots
  36 and 45 are real guard behaviour, not staged.
- Stub quirks visible in the shots (not UI bugs): the alert threshold shows
  "0.0" where the prior 4-week average was 0 (the stub's rule fires on any
  case above a zero baseline); the feed's first "Watch" item in some shots
  is the stub's sample SSE event ("Stub live feed connected"). The map's
  "Source: EpiClim (IDSP weekly reports) via stub" label likewise comes from
  the stub; the real backend will supply its own source string.
- Served with `npm run preview` (Vite proxy to the stub on :8000).

## Map shapes — source and vintage

District boundaries: `build/frontend/public/data/india_districts.geojson`
(755 features), sourced from
https://raw.githubusercontent.com/datta07/INDIAN-SHAPEFILES/main/INDIA/INDIA_DISTRICTS.geojson
(MIT licence). These are **Census 2011-era shapes, provisional** — not
current official boundaries. Districts created or renamed since 2011 may be
missing or misnamed. A current official boundary file has **not** been
obtained — open gap (see NEEDS). The app labels the shapes "Census
2011-era, provisional" on the map attribution and in About the data, and
the Admin screen's district mapping review lists unmatched names.

## Screenshots

| File | What it shows |
|---|---|
| `34-home-desktop-light.png` | Home, 1280px, light theme. India map coloured by district risk (grey = no data; one Watch district visible in the north — Solan, Himachal Pradesh), week slider on 13 Jun 2022, alert feed, Nipah/AES cluster watch labelled "investigate". |
| `35-home-phone.png` | Home, 360px wide. Map on top, alert feed below, nav scrolls horizontally. |
| `36-district-panel.png` | District click (Barwani, Madhya Pradesh): side panel with No-data badge, reason, 12-week trend, STALE freshness label, next action, "Bed reports not available" banner (bed feed 404s in the stub — no estimate shown), lab entry role-gated note, hover popup "Barwani — No data". |
| `37-report-desktop.png` | Report screen, desktop: clinic report form (name, facility, state, disease, district, week, cases, deaths, notes). |
| `38-report-phone.png` | Report screen, 360px wide. |
| `39-alerts.png` | Alerts screen: Dengue, High alerts with Acknowledge / Close buttons, "Delivery status not reported", admin recipient + threshold settings (saved on device). |
| `40-admin.png` | Admin screen: Users "not available" (no server endpoint), CSV import, data freshness + errors from GET /data-status, district mapping review. |
| `41-about.png` | About the data: sources, map-shape vintage, limits, licences. |
| `42-dark-theme.png` | Home, 1280px, dark theme (map background follows the theme). |
| `43-loading-state.png` | Loading state: risk-map response delayed — "Loading risk data…" and the map loading overlay. |
| `44-empty-alerts.png` | Empty state: Alerts filtered to Cholera + Low level — "No alerts match these filters." |
| `45-error-backend-down.png` | Error state: backend stopped — "Backend not reachable" banner, map grey with "Risk colours not available" note, alert feed and cluster watch both "not available", live updates off. |

## Live native screenshots (46–52) — real backend, no Docker, 25 Dec 2026

Shots 34–45 above were taken against a **temporary stub backend** (see the
note at the top of this file). Shots 46–52 were taken against the **real
native stack**: local PostgreSQL 16 (no Docker, no TimescaleDB), backend
started with `./start_native.sh` (uvicorn on 8000), frontend with Vite dev
on 5173, database loaded from `data/epiclim_clean.csv` (8,984 rows).
Taken with Playwright from the frontend's installed copy; the login used
the e2e admin account. The database holds TEST data from the fresh e2e run
(TEST clinic report, TEST alerts) — alerts in these shots are labelled
TEST and are not real outbreaks. First risk-map load after a backend
restart takes about a minute while the model trains; later loads are fast
(the cache is warmed by the first call).

| File | What it shows |
|---|---|
| `46-home-desktop-live.png` | Home, 1280px, live backend. Map coloured by real risk data for the week of 13 Jun 2022 (green Low, orange Watch, one red High at the south tip), week slider on 13 Jun 2022, "Week of 13 Jun 2022 · Source: EpiClim epiclim_clean.csv · 25 Dec 2026", Nipah/AES cluster watch. Logged out, so the alert feed fell back to the legacy feed ("GET /alerts (v2 feed not live yet)") — the v2 feed needs a login. |
| `47-district-panel-live.png` | District click (Gadchiroli, Maharashtra) against the live backend: "Low — within baseline", "Outbreak probability 0.02 for Dengue in the 2 weeks from 2022-06-13. Pooled PR-AUC 0.048 — low skill: investigate, do not treat as confirmed", "Data freshness STALE — 13 Jun 2022 (1656d ago)", "Next action: No action needed — routine weekly monitoring", "Free hospital beds — reported by hospitals: No hospital has reported free beds for this district", lab entry button. Logged in as e2e-admin · admin. The 12-week trend line shows "Trend not available: No data for Dengue in MAHARASHTRA" (the trend endpoint 404s for this district). |
| `48-alerts-live.png` | Alerts screen, live backend, logged in. Two TEST alerts for Dengue, correctly mapped from the backend's AlertOut shape: "High / Active — Pune, Maharashtra — Dengue — TEST: repeat trigger, 60 cases again — 60 cases vs threshold 50" (22 Dec 2026) and "TEST: escalation probe, unacknowledged Urgent" (15 Dec 2026), Acknowledge / Close buttons, "Source: GET /alerts/v2". |
| `49-report-live.png` | Report screen, live backend: clinic report form (name, facility, state, disease, district, week, cases, deaths, notes, "Send report"). |
| `50-admin-live.png` | Admin screen, live backend: Users "not available" (no server endpoint), CSV import, data freshness from GET /data-status — "Data ends 16 May 2022", "Database mode postgres", "Live not_available — No public machine-readable live weekly district feed exists", "Lab link ready_no_credentials — 0 lab results stored", "Email not_configured", "SMS msg91 — not_configured". |
| `51-home-phone-live.png` | Home, 360px wide, live backend. Map with real risk colours on top, week slider, alert feed below. The top nav overflows at this width ("About th…" is cut off) — known layout gap. |
| `52-terminal-native-start.png` | Terminal output of the real native run: `./setup_native.sh` (7 migrations applied, 8,984 rows loaded), `./start_native.sh` (dashboard 5173, backend 8000), `scripts/e2e_test.py` ("25 passed, 0 failed"). **This one is a rendering of verbatim terminal logs, not a photograph of a GUI terminal** (no GUI terminal exists in the sandbox) — the image says so at the bottom. |

## Known UI limitations (from these shots)

- The map is mostly grey for the latest week (13 Jun 2022) because most
  districts have no dengue report that week in EpiClim. Grey is no data,
  not safe — the legend says so.
- District names repeat across states, so the map colours by name and keeps
  the worst level per name (e.g. Aurangabad); the side panel always shows
  the clicked district's own level.
- The stub's SSE sample event appears as a "Watch" item in the feed in
  shots 34/35; with the real `/events` feed only real events will appear.

## Known UI limitations (from the live shots 46–52)

- The home alert feed loads once when the page loads. If you sign in
  afterwards, it still shows the logged-out fallback ("GET /alerts (v2
  feed not live yet)") until the page is refreshed — shot 47 shows this
  even though the user is signed in. The Alerts screen itself works
  (shot 48).
- Acknowledge / Close on the Alerts screen are saved on the device only
  (localStorage); the note on the screen says "until the server ack
  endpoint is live", but the server endpoint (`POST /alerts/v2/{id}/acknowledge`)
  is live and e2e-verified — the buttons are not wired to it yet.
- At 360px the top nav overflows and "About the data" is cut off (shot 51).
- The district panel's 12-week trend 404s for some districts (Gadchiroli
  in shot 47); the panel shows an honest "Trend not available" message
  instead of a chart.

## Real shadcn/ui + hero style (53–64) — live backend, 26 Dec 2026

Shots 53–64 were taken against the **live native stack** (local PostgreSQL 16, backend uvicorn on 8000, Vite dev on 5173, database loaded from `data/epiclim_clean.csv`, 8,984 rows). The frontend now uses **real shadcn/ui components** (Radix-based, registry new-york style) plus the black hero-card style from the @visionslides24 reference (black rounded card, outlined disease pill, bold white title, one short line, original orange spiked-virus SVG motif, subtle wave background — motif drawn for this project, no image copied). Login used the sandbox test admin account. The database holds TEST data from the e2e run (TEST clinic reports, TEST alerts) — alerts in these shots are labelled TEST and are not real outbreaks. Two 401 console errors appear in the log before sign-in: the logged-out alert feed tries `/alerts/v2` first and falls back to the legacy feed — expected behaviour, not a bug.

| File | What it shows |
|---|---|
| `53-home-desktop-shadcn.png` | Home, 1280px, logged out. Black hero card ("India outbreak watch", Dengue pill, virus motif), map with real risk colours for week 13 Jun 2022, alert feed showing the logged-out fallback ("No alerts for Dengue right now. Source: GET /alerts (v2 feed not live yet)"), Nipah/AES watch. |
| `54-home-signed-in-shadcn.png` | Same view after sign-in as e2e-admin (admin). The feed **refreshes on sign-in** (fixed gap from shots 46–52): both TEST alerts appear (Nagpur Watch, Pune High) with "Source: GET /alerts/v2", plus the sonner toast "Signed in as e2e-admin (admin)". |
| `55-district-panel-shadcn.png` | District click (Ahmadnagar, Maharashtra) in the shadcn Sheet: black hero header with district + "No data" pill + motif, "Cases — last 12 weeks: Trend not available: No data for Dengue in MAHARASHTRA", "Data freshness: No date reported", next action, "Free hospital beds — No hospital has reported free beds for this district", lab entry button. Map dimmed behind the Sheet overlay. |
| `56-alerts-shadcn.png` | Alerts screen: Nagpur Watch **Active** with Acknowledge / Investigate / False alarm / Close buttons; Pune High **Acknowledged** (no Acknowledge button — already acknowledged on the server); "Actions are saved on the server — the status shown is the server's"; admin settings honestly labelled a device draft. |
| `57-report-shadcn.png` | Report screen: black hero card ("Report cases"), shadcn form (name, facility, state, disease, district, week, cases, deaths, notes, "Send report"). |
| `58-admin-shadcn.png` | Admin screen: black hero card, Users "not available" alert, CSV import, data freshness (Data ends 16 May 2022, database mode postgres, live feed not_available). |
| `59-about-shadcn.png` | About the data: black hero card, Sources / Map shapes / Limits / Licences cards, text unchanged. |
| `60-home-dark-shadcn.png` | Home, 1280px, dark theme: near-black hero card with faint border, map and risk colours unchanged, both TEST alerts in the feed. |
| `61-home-phone-shadcn.png` | Home, 360px wide, signed in. Hero card, disease picker, map, alert feed below. **Nav still truncates "About the dat…" at this width** — the nav row scrolls horizontally, so the item is reachable, but it is still cut off visually. The child's "no longer cut off" claim does not hold in this shot. |
| `62-alerts-empty-shadcn.png` | Empty state: Alerts filtered to Cholera — "No alerts match these filters." Hero pill correctly switches to "Cholera". |
| `63-error-backend-down-shadcn.png` | Error state, backend stopped: "Backend not reachable" banner, map all grey with "Risk colours not available — the risk-map service did not answer. Districts are shown grey (no data), not safe.", "Alert feed not available: Backend said 500", cluster watch not available. |
| `64-loading-shadcn.png` | Loading state, backend just restarted with a cold forecast cache: "Loading risk data…" and the map grey awaiting colours, Nipah list already loaded, hero card showing the short text until the week loads. |

## Known UI limitations (from shots 53–64)

- At 360px the top nav still truncates "About the data" (shot 61). The nav row scrolls horizontally, so nothing is unreachable, but the label is cut off — a real layout gap, not fixed by the shadcn rewrite.
- At 360px the map strip is short: the hero card + controls take most of the viewport height and the map shows only a thin band until the user scrolls (shot 61).
- The district trend 404s for some districts (Ahmadnagar in shot 55) and the panel shows an honest "Trend not available" message instead of a chart — same gap as shot 47, backend-side.
- The logged-out alert feed tries `/alerts/v2` first (401 in the console) and falls back to the legacy feed — correct behaviour, but the 401s are noise in the console.

## Nav fix + .env expansion fix (65) — live backend, 26 Dec 2026 (evening)

Shot 65 was taken against the **live native stack** (fresh sandbox PostgreSQL 16.16, backend uvicorn on 8000, Vite dev on 5173, database loaded from `data/epiclim_clean.csv`, 8,984 rows, md5 `0e89a886ad162a9a136ad761259dbbe4`). It verifies the two defects reported as "still not fixed" after the shadcn/ui rebuild.

| File | What it shows |
|---|---|
| `65-home-phone-nav-fixed.png` | Home, 360px wide, logged out. **Nav fixed:** all five items — Map, Report, Alerts, Admin, About — fully visible on one row, no scrolling (measured: nav scrollWidth == clientWidth == 336; About's right edge at 318px of 360px). Below the `sm` breakpoint the About item shows the short label "About"; the full "About the data" returns at `sm` and up. Risk data loaded ("Week of 13 Jun 2022 · 345 districts reporting", "Live updates on"); first load after a backend restart still takes ~60–75s, so an earlier attempt at 8s still showed "Loading risk data…". |

## Known UI limitations (from shot 65)

- At 360px the map **still shows only a thin band** below the hero card + disease picker + week slider until the user scrolls — the map is loaded with real risk colours in shot 65, but the band is short. Not fixed by this change (nav + `.env` only).
- The logged-out alert feed still tries `/alerts/v2` first (401s in the console) and falls back to the legacy feed — correct behaviour, but noisy.

## 3D hero with the user's India-map clip (66–73) — live backend, 26 Dec 2026 (evening)

Shots 66–73 were taken against the **live native stack** (fresh sandbox PostgreSQL 16.16 installed from the local apt cache — the system apt update is wedged on a lock held by a boot-time replay process; cluster 16 main started by hand — `./setup_native.sh` exit 0: 7 migrations, load 8,984 rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`; backend uvicorn on 8000, Vite dev on 5173). The Home screen now opens with a **3D hero band**: the user's own India-map clip (`build/frontend/public/hero-india-virus.gif`, dark teal 3D India map with an orange glowing virus over north India, copied from the file she supplied — not regenerated, no placeholder) as a muted looping background, the black shadcn hero card overlaid with the title, live week and district count, and a **"View live map ↓"** button that collapses the hero and scrolls to the map, plus a **"Hide hero"** button (and a slim "Show 3D India hero ↑" bar to bring it back). The GIF is lazy-loaded; if it fails to load, or the user prefers reduced motion, a static first-frame fallback (`hero-india-virus-fallback.png`, extracted from the clip itself) is shown instead. The supplied GIF has a single frame, so it renders as a still, not an animation — used exactly as supplied. Cards and panels carry subtle 3D depth (layered soft shadows; a slight tilt on hover for desktop pointers only — never on mobile, never on the map). The About page now carries the one honest forecasting line (see below). Login used the sandbox test admin account (`e2e-admin`); its password had drifted from the e2e default, so it was reset in the sandbox DB only for this verification — no code, `.env` or repo file changed for it. The e2e test was run after the fresh setup to re-seed TEST alerts: **25/25 passed**, and the alerts in these shots are labelled TEST and are not real outbreaks. Two 401 console errors appear before sign-in (logged-out feed tries `/alerts/v2` first, falls back to the legacy feed) and two 404s when a district trend is missing — both pre-existing, not new.

| File | What it shows |
|---|---|
| `66-home-desktop-hero-3d.png` | Home, 1280px, logged out. 3D hero band: the dark teal India-map clip behind the black hero card ("India outbreak watch", Dengue pill, virus motif), "View live map ↓" / "Hide hero" buttons, "Week of 13 Jun 2022 · 345 districts reporting". Map below with real risk colours, alert feed ("No alerts for Dengue right now. Source: GET /alerts (v2 feed not live yet)"), Nipah/AES watch. |
| `67-district-panel-hero-3d.png` | District click (Seoni, Madhya Pradesh) in the Sheet, signed in: black hero header with "No data" pill, "Trend not available: No data for Dengue in MADHYA PRADESH", "Data freshness: No date reported", next action, "Free hospital beds — No hospital has reported free beds for this district", map dimmed behind the overlay, sign-in toast visible. |
| `68-alerts-hero-3d.png` | Alerts screen, signed in: two TEST alert rows (Pune High **Closed**, "TEST: repeat trigger, 60 cases again"; Pune High **Active**, "TEST: escalation probe, unacknowledged Urgent. TEST data only") with Acknowledge / Investigate / False alarm / Close buttons; "Source: GET /alerts/v2". |
| `69-report-hero-3d.png` | Report screen, signed in: black hero card ("Report cases"), shadcn form (name, facility, state, disease, district, week, cases, deaths). |
| `70-admin-hero-3d.png` | Admin screen, signed in: black hero card, Users "not available" alert, CSV import, data freshness (Data ends 16 May 2022). |
| `71-home-phone-hero-3d.png` | Home, 360px wide, logged out. Hero band with the clip and card, both buttons, week + district count; nav all five items on one row (measured: nav scrollWidth == clientWidth == 336); map with real risk colours below. |
| `72-home-dark-hero-3d.png` | Home, 1280px, dark theme, signed in: near-black hero card over the clip, map and risk colours unchanged, both TEST alerts in the feed. |
| `73-about-hero-3d.png` | About the data: the honest line is visible — "Forecasts — gradient boosting for outbreak probability (model hgb_outbreak_prob_v1). The prototype used Prophet as the main forecaster with XGBoost as a second opinion, but they lost to predicting zero on Maharashtra dengue (2021 MAE: predicting zero 8.94 vs Prophet 14.1 cases/week), so the product no longer uses them for forecasting." The stale "forecasts can go negative" and "thin states cannot be forecast" limits were also corrected (low-skill PR-AUC 0.0476 line; pooled forecast for thin states). |

## Known UI limitations (from shots 66–73)

- At 360px the map **still shows only a short band** below the hero + disease picker + week slider until the user scrolls (shot 71) — but the hero now collapses with one tap ("View live map ↓" / "Hide hero"), which is the mitigation for it.
- The district trend 404s for some districts (Seoni in shot 67) and the panel shows an honest "Trend not available" message instead of a chart — same backend-side gap as shots 47 and 55.
- In shot 72 the live-updates indicator briefly reads "Connecting…" after the theme toggle; the feed itself still shows the live TEST alerts. Transient, not chased.
- The logged-out alert feed still tries `/alerts/v2` first (401s in the console) and falls back to the legacy feed — correct behaviour, but noisy.

## Bed reporting + bed surge alerts (90–94) — live backend, 26 Dec 2026

Shots 90–94 were taken against the **live native stack** (fresh sandbox PostgreSQL 16.16, `./setup_native.sh` exit 0: 8 migrations incl. 009, load 8,984 rows / 796,427 cases, md5 `0e89a886ad162a9a136ad761259dbbe4`; backend uvicorn on 8000, Vite dev on 5173; e2e 38/38 passed first, so the TEST bed data in these shots is the e2e data). Signed in as the sandbox-only `bed-shots` admin. Numbers 83–89 are skipped here because a concurrent worker's screenshot series already uses 74–84 — the bed shots are numbered 90–94 to avoid colliding with it.

| File | What it shows |
|---|---|
| `90-report-beds-form.png` | Report screen, "Report beds" section filled in (Screenshot Test Hospital, Pune, total 100, free 4, reported by "Screenshot tester", TEST ticked). The form was filled for the shot and NOT submitted — no extra report was created. |
| `91-district-panel-test-beds.png` | Pune district panel with "Show TEST bed reports" ticked: "E2E Test Hospital TEST — 6 free of 100, Reported 26 Dec 2026, ICU free 0, flagged as a possible duplicate" and "E2E Test Hospital 2 TEST — 15 free of 100", "Source: hospital-reported free beds · 26 Dec 2026 · TEST view — test rows included". The live view (toggle off) shows no beds for Pune — the TEST rows never appear in it. |
| `92-alerts-bed-surge.png` | Alerts screen with the "Beds" disease filter: a Warning Active alert ("TEST: Free beds at E2E Test Hospital 2, Pune, Maharashtra fell from 40 to 15 — a drop of 62.5% … 15 free of 100 total beds (15.0%)", bed line "E2E Test Hospital 2 — 15 free of 100 beds (15.0%)") and a High Closed alert ("TEST: Only 6 free beds of 100 total beds (6.0%) at E2E Test Hospital … below the 10% low-beds threshold"). |
| `93-bed-alert-deliveries-test-logged.png` | Rendering (not a GUI photo — same precedent as shot 52) of the real response to `GET /alerts/v2/7/deliveries`: 4 outbox records, all `test-logged` — SMS "TEST ALERT URGENT: Only 4 free beds of 100 at E2E Test Hospital, Pune, reported 2026-12-26 09:00. Free beds 4.0% — below the 10.0% low-beds threshold…" and the matching email with subject "TEST ALERT — Urgent: Beds at E2E Test Hospital, Pune, Maharashtra (4 free of 100, reported 2026-12-26)", plus the second pair for the 15:00 duplicate report (6 free). Phone masked (********9999) as in the outbox. Nothing was sent. |
| `94-admin-bed-settings.png` | Admin screen, "Bed alert settings": low-beds threshold 10, drop threshold 50, pause unchecked, "Save bed settings" (server-saved, admin only). |

## Known UI limitations (from shots 90–94)

- The district panel's beds list sits low in a tall panel: at 1280×900 the TEST rows only show after scrolling the panel down (shot 91 was taken scrolled). On a phone the beds card needs the same scroll.
- The Alerts screen's "Alert settings (admin)" card still says "Device draft — no server settings endpoint exists yet" — that is the OLD case-alert settings card. Bed settings live on the Admin screen instead (shot 94); the old card was not touched.
- The bed alert rows say "Delivery status not reported" on the Alerts screen even though the deliveries exist in the outbox (shot 93) — the screen does not fetch `GET /alerts/v2/{id}/deliveries`. The delivery proof is the outbox rendering, not the row.

## Title fulfilment (81–87) — live backend, 26 Dec 2026

Shots 81–87 were taken against the **live title-verification stack**
(fresh sandbox PostgreSQL 16.16, database `epidemic_title`: migrations
001–006, 008–010, load 8,984 rows / 796,427 cases, md5
`0e89a886ad162a9a136ad761259dbbe4`; backend uvicorn on 8002, built
frontend preview on 5176 proxying to 8002; `npm run build` exit 0).
The DB holds the e2e TEST data from the verification run (TEST clinic
report, TEST bed reports, forecast-surge alerts), so TEST rows in
these shots are labelled TEST. Numbers 88–89 are free; 90–94 belong
to the concurrent bed agent.

| File | What it shows |
|---|---|
| `81-syndromes-febrile-desktop.png` | Syndromes screen, Febrile (vector-borne fever), all states: "rising" badge, "10,992 reported cases in the EpiClim stream · newest data 2022-06-13", weekly chart. The single tall spike is real data (one very large reported week dominates the scale). |
| `82-outbreaks-desktop.png` | Outbreaks screen: "86 detected signals — 42 alerts, 44 AES clusters", newest data 2022-06-13, first rows are TEST bed alerts labelled "TEST — not a real outbreak". |
| `83-district-panel-reasons-desktop.png` | District panel for Khargone (West Nimar), Madhya Pradesh, Dengue: the state-trend fallback working live — "District trend not available for Khargone (West Nimar)… Showing the state trend instead — this is Madhya Pradesh as a whole, not Khargone (West Nimar). 1,423 cases in 12 weeks — state trend for Madhya Pradesh". |
| `84-report-syndrome-options-desktop.png` | Report form, disease dropdown open: the three syndrome options "Fever (syndrome) — before diagnosis", "Diarrhoea (syndrome) — before diagnosis", "Brain fever / AES (syndrome) — before diagnosis", plus the note "No diagnosis yet? Pick a syndrome… It is tracked separately from confirmed disease counts." |
| `85-syndromes-phone.png` | Syndromes screen at 360px: hero, pickers, "rising" badge, chart. Nav scrolls horizontally (Map is cut at the left edge; the active item stays visible). |
| `86-outbreaks-phone.png` | Outbreaks screen at 360px: filters, "86 detected signals", first TEST bed alert row. |
| `87-district-panel-forecast-reasons-desktop.png` | District panel for Tapi, Gujarat, Dengue: "Outbreak probability 0.00… Pooled PR-AUC 0.048 — low skill: investigate, do not treat as confirmed" plus the full "Why this forecast — the model's inputs, in words" list (most recent report 2015-07-27, 9 cases; 1 report in the last 4 weeks; weeks since previous report 144; same-season rate 50%; model line), trend "184 cases in 12 weeks", STALE — 13 Jun 2022 (1657d ago). |

## Known UI limitations (from shots 81–87)

- The Syndromes trend chart (shots 81, 85) scales to the biggest week, so a single large reported week flattens the rest of the line into near-zero. Honest, but hard to read — a log scale or a "spike week" callout would help; not built.
- At 360px the seven-item nav scrolls horizontally (shots 85–86); the first item can sit half off-screen. Reachable, but the active item is what stays visible.
- A district with no reports for the chosen disease shows the "no reports" note instead of reasons (by design), and a district whose map name differs from EpiClim (Ahmadnagar) shows the state trend, not its own — both are honest fallbacks, but the panel does not yet say *why* the names differ.

## Full India map — current boundaries (98–102) — live backend, 26 Dec 2026

Shots 98–102 were taken against the **live native stack** (fresh sandbox
PostgreSQL 16.16, database loaded from `data/epiclim_clean.csv`, 8,984
rows, md5 `0e89a886ad162a9a136ad761259dbbe4`; backend uvicorn on 8000,
built frontend preview on 5174 proxying to 8000; `npm run build` exit 0).
They verify the map fix: the boundary file is now BharAtlas LGD
districts 2026 (786 drawn districts, 36 states/UTs, CC-BY-4.0) instead of
the 2014 datta07 file (755 districts), with state outlines dissolved
from the same file, and the view is fitted to the shapes' own bounding
box (lon 68.18–97.41, lat 6.75–37.09). Note: shots 77–81 of the same
names were first taken during this work and then renumbered to 98–102,
because parallel agents had already used 77–81 for other shots
(guide demo, title screens); the files are the same images, renamed.
The old 77–81 numbers therefore refer to other agents' shots, not
these. Screenshots were taken with Playwright; the page's own
screenshot path timed out at the 30 s default while fonts/MapLibre
settled, so the shots use `animations: 'disabled'` and a 90 s timeout
— the page itself was fine.

| File | What it shows |
|---|---|
| `98-home-full-india-desktop.png` | Home, 1280×900, hero hidden, "Show whole India": the whole country in frame — Ladakh/J&K at the top, Kanyakumari at the bottom, all NE states, state outlines visible. Andaman & Nicobar are two tiny dots bottom-right in the sea (only a few pixels at national zoom — that is why the toolbar has a one-tap zoom for them). |
| `99-home-full-map-expanded.png` | Same, with "Full map" expanded (alert feed hidden): the whole country fills the full width, state labels visible (Haryana, Delhi, Rajasthan, Uttar Pradesh, Sikkim, Arunachal Pradesh, Assam, Nagaland, Meghalaya, Manipur, Tripura, Mizoram, Bihar, West Bengal, Jharkhand, Madhya Pradesh, Chhattisgarh, Odisha, Gujarat, Maharashtra, Telangana, Andhra Pradesh, Karnataka, Goa, Dadra/Nagar Haveli/Daman & Diu), Andaman chain visible bottom-right. |
| `100-andaman-nicobar-zoom.png` | "Andaman & Nicobar" one-tap zoom: the island chain clearly drawn — North & Middle Andaman, South Andaman, Nicobars. Proves the islands are in the boundary file, not missing. |
| `101-home-full-india-phone.png` | Home at 360px: the whole country fits in the map band (small, as on any phone), "Jump to state" label on one line, toolbar scrolls horizontally instead of wrapping. The map band is short (~210px) because the header, disease bar, toolbar and slider share a 360×800 screen — the user taps a state or "Full map" to see more. |
| `102-jump-to-telangana.png` | "Jump to state" → Telangana: the map zooms to central India with the Telangana label in the centre, Maharashtra / Andhra Pradesh / Odisha / Karnataka around it. The dropdown lists all 36 states/UTs (verified: 36 options). |

## Known UI limitations (from shots 98–102)

- At 360px the map band is short (~210px) and the attribution pill
  overlaps the map's middle; the whole country still fits, but a
  district tap needs a zoom first. The "Full map" button on a phone
  hides the feed column but the column is already 62vh, so it gains
  little height — the real gain on a phone is the state zoom.
- The disease bar on a 360px phone still wraps its source line
  ("Week of 13 Jun 2022 · Source: EpiClim epiclim_clean.csv · 26 Dec
  2026") across three lines even though the bar scrolls horizontally;
  the source span has no `whitespace-nowrap`. Cosmetic only.
- Puducherry is drawn as 2 districts (Puducherry, Karaikal) in the new
  file; Mahe and Yanam are not separate shapes (they were 4 features
  in the old file). Small enclaves; recorded, not invented.

## Guide demo pack (74–79) — live backend, 26 Dec 2026

Shots 74–79 were taken for `docs/GUIDE-DEMO.md` against an **isolated
demo stack** (fresh PostgreSQL 16 database `epidemic_guide_demo`, 9
migrations, load 8,984 rows / 796,427 cases, md5
`0e89a886ad162a9a136ad761259dbbe4`; backend uvicorn on 8003, Vite dev on
5175 with `VITE_API_PROXY_TARGET=http://127.0.0.1:8003`). The isolation
was deliberate: a second job was using the shared database at the same
time (its forecast alerts and TEST rows were appearing in it), so the
demo got its own database to keep the shots deterministic. The demo
database holds exactly one TEST clinic report and one TEST alert (Pune,
Dengue, 60 cases, 26 Dec 2026); the live view stayed at 8,984 rows and
the outbox stayed empty (nothing sent). Signed in as the demo-only
login `guide-demo` (admin). Shot 75 is a rendering of the verbatim live
`/forecast2` response, labelled as such in the image — not a screenshot
of the app. The demo backend/frontend were stopped after the shots; the
database persists and the seed script (`scripts/guide_demo_seed.py`)
recreates the demo state.

| File | What it shows |
|---|---|
| `74-home-map-guide-demo.png` | Home, 1280px, logged out, hero collapsed ("View live map ↓"). Dengue, "Week of 13 Jun 2022 · 345 districts reporting", real risk colours (red high / amber watch / green low / grey no data), week slider at 13 Jun 2022, Nipah/AES cluster watch (Bhandara, Maharashtra, 7 Oct 2019, 4 cases — investigate, not confirmed Nipah). Alert feed shows the logged-out fallback ("No alerts for Dengue right now. Source: GET /alerts (v2 feed not live yet)"). Map shapes are the BharAtlas 2026 set, 786 districts; the database holds 795 districts, so 9 districts have data but no shape. |
| `75-forecast-top5-guide-demo.png` | Rendering of the live `GET /forecast2?top=5` response (26 Dec 2026): Nagpur 0.2153, West Singhbhum 0.2006, Balod 0.1900, Kalaburagi 0.1820, Morena 0.1777 — all Acute Diarrhoeal Disease, as of 13 Jun 2022, next 2 weeks, probability of a REPORTED outbreak. The image carries the honesty notes (June 2022, stale by construction; pooled PR-AUC 0.048, precision@20 0.087; a retrain re-ranks the top slightly). |
| `76-district-panel-guide-demo.png` | District panel for Kalaburagi, Karnataka (top-5 #4), Acute Diarrhoeal Disease: "High — act now", outbreak probability 0.18, plain-words reasons (most recent report 30 May 2022, 16 cases; 24 weeks since the previous report; same-season rate 14%), a real 12-week trend chart (391 cases in 12 weeks), "STALE — 13 Jun 2022 (1657d ago)". The click probe aimed at Nagpur and landed on Kalaburagi instead — the panel is captioned for the district it actually shows. |
| `77-alert-test-guide-demo.png` | Alerts screen, signed in: the single TEST alert — Pune, Maharashtra, Dengue, High, Active, 26 Dec 2026: "TEST: clinic reported 60 Dengue cases on 2026-12-26, above the fixed threshold of 50 (no facility history yet). TEST data only." "60 cases vs threshold 50 · Delivery status not reported." Acknowledge / Investigate / False alarm / Close buttons; "Source: GET /alerts/v2". |
| `78-alert-closed-guide-demo.png` | Same alert after Acknowledge → Close in the UI: status Closed, toast "Alert closed on the server." Server audit verified: created → acknowledge → close, actor guide-demo. |
| `79-data-status-guide-demo.png` | Admin screen, "Data freshness and errors" (source: GET /data-status): Data ends 16 May 2022, latest Maharashtra dengue week 16 May 2022, database mode postgres, live feed not_available. Note: "Data ends" is the last Maharashtra-dengue week; the newest row in the whole file is 13 Jun 2022 (SQL-verified) — the pack says both. |

## Known UI limitations (from shots 74–79)

- The map-click probe for the district panel is imprecise: aiming at
  Nagpur landed on Kalaburagi (shot 76). The panel itself is correct
  for the district it shows; the demo pack captions it as Kalaburagi.
- At 1280px the Admin screen's "Data freshness" card is cut off at the
  bottom of the viewport in shot 79 (the live-feed line is half
  visible); the key lines (Data ends, latest week, database mode) are
  visible.

## Full-India map fix, 27 Dec 2026 (shots 103–105)

Verified LIVE in real Chromium (Playwright, built frontend served
by `vite preview`, backend API intercepted with fixture risk data —
Postgres is not installed in this sandbox, so the risk rows are
fixtures, labelled as such; the map shapes, fit and bounds are the
real built app). The check reads `window.__riskMap.getBounds()` and
compares it with the country bbox lon 68.18–97.41, lat 6.75–37.09.

| File | What it shows |
|---|---|
| `103-map-full-india-desktop.png` | Home at 1440×900, hero collapsed by default, dark command-map canvas, whole India in frame top to bottom (Kashmir to Kanyakumari, Andaman islands visible bottom-right), high-risk districts red with glowing dots (Nagpur, Pune, Kalaburagi — fixture data), legend "High — act now · Watch — rising · Low — within baseline · No data — never safe", hint chip "Drag to move · Scroll to zoom · Click a district to open it". Visible bounds lon 53.18–112.41, lat 6.64–37.18, zoom 3.71 — contains whole India: yes. |
| `104-map-full-india-after-reset.png` | Same desktop view after deliberately dragging the map away (bounds moved to lat 14.58–43.33, whole India NOT in frame) and pressing "Show whole India": bounds back to lon 53.18–112.41, lat 6.64–37.18 — contains whole India: yes. Proves the reset works and that a deliberate pan is left alone until reset. |
| `105-map-full-india-phone.png` | Home at 360×800: whole India in frame in a tall (~457 px) map, Kashmir to Kanyakumari, red high-risk districts with glow dots. Visible bounds lon 65.93–99.66, lat 0.14–42.19, zoom 2.91 — contains whole India: yes. (Before the minZoom fix the same phone showed only lat 11.65–33.03.) Alerts scroll below the map. |

## Known UI limitations (from shots 103–105)

- The risk colours in shots 103–105 are fixture data (3 high-risk
  districts), not the live backend — the live backend needs
  Postgres, which this sandbox does not have. The shapes, fit,
  bounds, glow dots, hover text and reset behaviour are the real
  built app.
- On a 360 px phone the map is 62vh tall and the alerts sit below
  the fold (scroll down to them); the week slider and legend are
  below the map, not overlaid on it.

## Render feature test, 27 Dec 2026 (shots 106–120)

Live Render test, Firefox in the sandbox (Chromium cannot use the
sandbox egress proxy). Full table: docs/RENDER-FEATURE-TEST.md.
106 home desktop, 107 after "Show whole India", 108 district-click
attempt (no map canvas — no WebGL2 in headless Firefox), 109 outbreaks
(still loading at 5 s), 110 syndromes (still loading at 5 s),
111 alerts desktop, 112 report, 113 admin, 114 about, 115 sign-in
dialog, 116 home phone 360 px, 117 alerts phone, 118 home WebGL
retry, 119 outbreaks after 20 s (44 signals — PASS), 120 syndromes
after 20 s (Febrile rising — PASS). 121 was a duplicate of 112 and
was removed. PDF: workspace/your_files/iomp-render-feature-test.pdf.

## Live native verification, 27 Dec 2026 (shots 129–134)

Verified LIVE against the local native stack (Postgres 16, 8,984 rows /
796,427 cases; hospital infrastructure 433 rows loaded; backend
uvicorn on 127.0.0.1:8000, Vite dev on 127.0.0.1:5173), real Chromium
via Playwright, 1440×900, logged out. Frontend is commit 6e50972
(About removed from nav, plain-language "About this data" strip on
Home, "What does this mean?" lines, map maxBounds fix). Map bounds at
load: lon 42.19–123.40, lat 5.87–37.79, zoom 3.25 — whole India in
frame (Kashmir to Kanyakumari, all NE states).

| File | What it shows |
|---|---|
| `129-home-desktop.png` | Home, full India map in frame, risk colours for week 13 Jun 2022 (green Low, amber Watch, red High at the south tip), "About this data — in plain words" strip (red = attention now, amber = watch, grey = no data, never safe; forecast about 1 in 11 alerts real; no COVID data, so no corona prediction; beds are state totals from Health Dynamics of India 2024-25, as on 31 Mar 2025). Alert feed shows the logged-out fallback ("No alerts for Dengue right now. Source: GET /alerts (v2 feed not live yet)"). What it means: the map is the whole country at a glance, and the plain-words strip says what each colour means. Next: sign in to see the live alert feed. |
| `130-outbreaks-desktop.png` | Outbreaks: "44 detected signals, 44 AES clusters". Each card is an AES cluster labelled "investigate, never confirmed Nipah" (Bhandara 7 Oct 2019, 4 cases; Wardha 26 Aug 2019, 9 cases; Muzaffarpur 9 Jul 2018, 5 cases). What it means: these are past clusters worth investigating, not confirmed Nipah. Next: pick a cluster and check its district. |
| `131-syndromes-desktop.png` | Syndromes: Febrile (vector-borne fever), "rising", 10,992 reported cases in the EpiClim stream, newest data 2022-06-13, with a weekly trend chart. What it means: fever reports are climbing before any diagnosis is confirmed — the early warning. Next: watch the Febrile line week by week. |
| `132-district-panel.png` | District panel for Pune, Maharashtra (Dengue), opened by clicking the map: Watch — rising, outbreak probability 0.09 for the next 2 weeks, "Why this forecast — the model's inputs, in words" (most recent report 2022-05-16, 12 cases; model hgb_outbreak_prob_v1, pooled PR-AUC 0.048 — low skill: investigate, do not treat as confirmed), "Cases — last 12 weeks: 596 cases", "What does this mean? Pune reported 596 Dengue cases in the last 12 weeks. Cases are roughly steady. Keep watching this district.", and "Data freshness: STALE — 13 Jun 2022 (1658d ago)". What it means: Pune needs watching, not action, and the data is old — the panel says so plainly. Next: ask the district team to confirm this week's reports and re-check in 7 days. |
| `133-district-beds.png` | Same Pune panel scrolled to beds: "Total hospital beds in the state — real, published: 73,466 beds in Maharashtra" with the facility breakdown (CHC 14,978; DH standalone 8,798; DH as Medical College 1,891; Medical College standalone 22,417; PHC 17,888; SDH standalone 7,494; SDH as Medical College 0), source Health Dynamics of India 2024-25 (MoHFW), as on 31 Mar 2025 — "State total only — no district-level bed data exists publicly, so this is NOT the district's beds. These are total beds, not free beds." Below: "Free hospital beds — reported by hospitals: No hospital has reported free beds for this district." What it means: the state has 73,466 beds in total, but nobody knows how many are free in Pune right now, because no hospital has reported. Next: hospitals need to report free beds for the surge alerts to work. |
| `134-admin-beds.png` | Admin (logged out): Users ("User management is not available — the server has no user-list endpoint yet"), Import weekly data (CSV upload, same format as POST /ingest), Data freshness and errors (Data ends 16 May 2022, latest Maharashtra dengue week 16 May 2022, database mode postgres, live feed not_available — no public machine-readable live weekly district feed exists; IHIP is login-only). What it means: this is the control room — data ends May 2022 and there is no live feed until a health authority exports from IHIP. Next: sign in as admin to manage users and import new data. |

## Known UI limitations (from shots 129–134)

- The Home alert feed, logged out, still falls back to the legacy feed
  ("GET /alerts (v2 feed not live yet)") — the v2 feed needs a login.
  The same fallback was in shots 46 and 53.
- The top-right "Connecting…" (live-update stream) was still showing
  when shot 129 was taken.
- The browser console shows repeated 401s for GET /alerts/v2
  (the v2 alert feed needs a login); logged out, Home falls back to
  the legacy feed, which is the message visible in shot 129. The
  beds panel itself loaded fine (GET /api/v2/beds returns 200
  logged out) and the visible screens show no error.
- On Syndromes the trend chart's x-axis labels are cut off at the
  bottom of the 900 px viewport (chart continues below the fold).

## Button / alarm fix verification, 27 Dec 2026 (shots 141–146)

Taken 27 Dec 2026, 17:00–17:30 IST, in headless Chromium (Playwright
1.66.1) at 1440×900 (desktop) and 360×800 (phone), signed in as the
sandbox admin, against the production build served statically from a
throwaway copy with `VITE_API_URL=http://127.0.0.1:8000` baked in,
talking to the sandbox backend on `http://127.0.0.1:8000` (8,984 live
rows). Demo data was seeded first (`scripts/demo_seed_4_districts.py`:
12 open TEST alerts for Pune, Nagpur, Adilabad and Rangareddy) and
cleaned up afterwards (`scripts/demo_cleanup_4_districts.py`: live rows
back to 8,984, TEST rows 0 in every table). Every action below was
clicked live in the browser and re-checked against the server. The full
per-button table is in `docs/BUTTON-AUDIT.md`.

| File | What it shows |
|---|---|
| `141-home-signed-in-alert-feed.png` | Home, signed in, in dark mode (the theme toggle had just been clicked — the header button reads "Light"). Whole India map in frame, week slider honestly disabled with the label "Only 1 week of data — 13 Jun 2022", and the alert feed showing the live v2 TEST alerts — "Source: GET /alerts/v2", no "v2 feed not live yet": Rangareddy, Telangana — Dengue (64 cases, threshold 48.0), Adilabad, Telangana — Dengue (70 cases, threshold 54.7), Nagpur, Maharashtra — Dengue (66 cases), each labelled "TEST: … DEMO data only — not real 2026 cases." What it means: signing in turns on the live alert feed, and the demo alerts are clearly marked as test data. Next: open Alerts to act on one. |
| `142-alerts-acknowledge-close.png` | Alerts screen after three live clicks: Rangareddy — Dengue still Active; Adilabad — Dengue now "Investigating"; Nagpur — Dengue now "Closed"; Pune — Dengue now "Acknowledged" (bottom of the shot). Toast at bottom right: "Alert closed on the server." Each status was confirmed by a fresh GET /alerts/v2 (ids 13 acknowledged, 15 investigating, 14 closed). What it means: Acknowledge, Investigate and Close really change the alert on the server — the status on screen is the server's, not a local pretence. Next: a district officer would acknowledge the alerts for their own district. |
| `143-report-submitted.png` | Report screen: "Report filed — reference 10. TEST report: labelled TEST, not shown in live views." (toast bottom right: "Report filed — reference 10.") Filed as Verify Tester, PHC Verify, Pune, Dengue, 7 cases, week 21 Dec 2026, with the "This is a TEST report" box ticked (on by default). The report was confirmed in the database (`clinic_reports` id 10, 7 cases, `is_test=true`) and deleted again in cleanup. What it means: a clinic can file a report in under a minute and gets a reference number back; a test report can never leak into the live numbers. Next: file a bed report from the same screen when beds change. |
| `144-admin-import-test-toggle.png` | Admin screen: "Created verify-test@test.local (viewer)." above the "Import weekly data" card, where the TEST upload box is ticked and the file `admin_test_import.csv` was imported: "TEST upload: 1 rows added, 0 rejected. New latest date: 2022-06-13. Stored in disease_reports table (Postgres). TEST rows are labelled is_test=true and never appear in live views or alerts." The row landed in the database as id 9018 (Mumbai, Dengue, 4 cases, `is_test=true`) even though the file itself said `is_test=false` — the toggle is what marked it. Below, "Data freshness and errors" still shows data ending 16 May 2022. What it means: an admin can add a user and safely import a test file without touching live data. Next: a real weekly file from IHIP would be imported with the box unticked. |
| `145-district-panel.png` | District panel for Dangs, Gujarat (Dengue), opened by clicking the map after jumping to Maharashtra: "No data" badge, "Close panel ✕" button at the top, "No reports of Dengue in Dangs, Gujarat — the model has nothing to learn from here, so its probability is low." Under "Cases — last 12 weeks": "District trend not available for Dangs (No data for Dengue in Gujarat.) Showing the state trend instead — this is Gujarat as a whole, not Dangs." — 804 cases in 12 weeks, state trend for Gujarat. What it means: clicking any district opens its panel, and when the district itself has no data the panel says so plainly and shows the state picture instead, labelled as the state picture. Next: click Close panel and pick another district. |
| `146-home-phone-360.png` | Home on a 360 px phone, signed in (toast: "Signed in as admin@test.local (admin)."). The nav wraps to two rows (Map, Report, Alerts, Outbreaks / Syndromes, Admin), "Show whole India" is first and visible without scrolling, and the whole India map is visible as a full map, not a thin band (496 px tall). What it means: the same command screen works on a phone a field officer would actually carry. Next: tap a district on the phone to open its panel. |

## Known UI limitations (from shots 141–146)

- Shot 141 is in dark mode (the theme toggle was clicked just before the
  shot was taken); the rest of the desktop shots are back in light mode.
- The week slider cannot move — by design: the risk feed carries exactly
  one week (13 Jun 2022), so the slider is disabled and says so.
- In shot 145 the panel is for Dangs (Gujarat), not a Maharashtra
  district: the map was zoomed to Maharashtra and Dangs sits on its
  border, in frame. The district-trend 404 behind it is handled by the
  labelled state-trend fallback, which is what the panel shows.
- One 401 appears in the browser console before sign-in (the v2 feed
  needs a login — expected); after sign-in there are no console errors.
- Lab Cancel and False alarm were not clicked live in this run (see
  `docs/BUTTON-AUDIT.md`); the island buttons and map zoom + / − were
  last clicked live by the frontend agent earlier on 27 Dec 2026.
