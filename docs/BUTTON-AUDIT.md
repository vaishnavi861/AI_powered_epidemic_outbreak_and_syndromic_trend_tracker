# Button audit — what each control did before, what it does now, and how it was checked

Verified live 27 Dec 2026, 17:00–17:30 IST, in headless Chromium (Playwright
1.66.1, bundled Chromium) against the production build served statically
from `/tmp/test-frontend-dist` with `VITE_API_URL=http://127.0.0.1:8000`
baked in, talking to the sandbox backend at `http://127.0.0.1:8000`
(8,984 live rows). The committed frontend still defaults to `/api`
(verified: no `127.0.0.1:8000` string in `build/frontend/dist`); the test
copy was never committed. `npm run build` exit 0.

Two fix commits are covered: `67c2103` (Alerts / Report / Admin / Login,
alerts agent) and `339fb57` (frontend buttons, frontend agent).
"Clicked live" means: clicked in the real browser and the result was
seen on screen and, where a server state exists, confirmed by a fresh
`GET` afterwards. Anything else is labelled exactly as it was checked.

## How to read the "Checked" column

- **Clicked live** — clicked in Chromium and the on-screen + server result seen.
- **Clicked live (earlier run)** — clicked live by the frontend agent on
  27 Dec 2026 in its own Chromium run (commit `339fb57` message); not
  re-clicked in this run.
- **API / build level only** — checked by `curl`, a database read, or the
  build/test run, not by a browser click.
- **Code level only** — the code is present and read; not exercised live.

## Frontend fixes (commit `339fb57`)

| Button / control | Screen | Before | After | Checked |
|---|---|---|---|---|
| Show whole India | Home | Programmatic `fitBounds` set `userMoved`, so the resize re-fit flag was poisoned — after a manual "Show whole India" the map no longer re-fit the whole country on resize, and at short heights lat 22.5–23.0 was left out of frame. | Only real user gestures set `userMoved`; "Show whole India" re-fits the whole country and the resize re-fit works again. | **Clicked live** — clicked, whole India re-fit, and the `Showing: Maharashtra` label cleared. Resize re-fit at 520 px height: clicked live (earlier run) only, not re-run here. |
| Map container (no button — the 5 px collapse) | Home | At short desktop heights (e.g. 1280×520) header + toolbars + slider + About strip ate the viewport and the map column collapsed to ~5 px tall. | Map keeps a 320 px minimum on desktop and the screen scrolls instead of crushing it. | **Clicked live (measured)** — `#live-map` measured 474 px tall at 1440×900 and 496 px at 360×800 in this run. The 1280×520 case itself: clicked live (earlier run) only. |
| Jump to state | Home | If the boundary file failed, the state list was empty and there was no fallback; no visible "Showing" label. | Falls back to `FALLBACK_STATES` if the boundary file fails, and shows `Showing: <state>` (cleared by "Show whole India"). | **Clicked live** — picked Maharashtra, `Showing: Maharashtra` appeared; "Show whole India" cleared it. Fallback list itself (boundary-file failure): code level only — the boundary file loaded fine here. |
| Week slider | Home | Looked usable with exactly one week of data but could never move; a missing week left `weekIdx` at −1 and froze the slider effect. | Honestly disabled when the feed returns one week, with the label `Only 1 week of data — 13 Jun 2022`; `weekIdx` is clamped to the newest week. | **Clicked live (seen + measured)** — label visible on Home, slider `aria-disabled` true. No drag attempted: a disabled slider has nothing to drag. |
| District click → DistrictPanel Close | Home → panel | Panel opened but the only close control was the Sheet's built-in X, dark on the black hero header and hard to see. | Visible `Close panel ✕` button in the panel header. | **Clicked live** — map click opened "Details for Dangs district"; clicked `Close panel ✕`; panel gone (0 matching elements after). |
| Lab Cancel | District panel → lab entry | No Cancel on the lab dialog. | Cancel button added to the lab dialog (`DistrictPanel.tsx:521`). | **Code level only** — button present in code; the lab form was not opened in this run (lab entry is role-gated and was not part of the required clicks). |
| Login Cancel | Sign-in dialog | No visible Cancel — only the Dialog's built-in X, same contrast problem. | Visible Cancel button (`App.tsx:164–168`). | **Clicked live** — opened the dialog, clicked Cancel, dialog closed; then re-opened and signed in. |
| Theme toggle | Header | (Already present; the fix pass verified it.) Toggles light/dark. | Same behaviour, verified after the other fixes. | **Clicked live** — clicked "Switch to dark theme", `<html>` gained class `dark`, button flipped to "Switch to light theme". Screenshot 141 is the dark-mode result; toggled back to light afterwards. |
| Show 3D India hero | Home | Hero open by default, taking ~200 px off the map. | Collapsed by default; `Show 3D India hero ↑` opens it on demand. | **Clicked live** — clicked, the hero section (`India outbreak watch — 3D map preview`) appeared; closed again. |
| District click (panel open) | Home map | Click opened the panel; a district with no data 404'd with no labelled fallback. | Click opens the panel; a missing district trend shows the labelled state-trend fallback instead of a bare error. | **Clicked live** — Dangs, Gujarat opened; panel says "District trend not available for Dangs (No data for Dengue in Gujarat.) Showing the state trend instead — this is Gujarat as a whole, not Dangs." (The 404 for the district trend is in the console; the fallback is what the user sees.) |
| Map zoom + / − | Home map | Present. | Present, unchanged. | **Seen, not clicked** — the + / − controls are visible in screenshots 141 and 145. Clicked live (earlier run) only. |
| Andaman & Nicobar / Lakshadweep island buttons | Home | Present. | Present, unchanged. | **Not clicked in this run** — clicked live (earlier run) only. |

## Alerts / Report / Admin / Login fixes (commit `67c2103`)

Seeded for the check: `scripts/demo_seed_4_districts.py` — 12 open TEST
alerts (ids 13–24), all `is_test=true`, status `new`. Live rows stayed
8,984 throughout.

| Button / control | Screen | Before | After | Checked |
|---|---|---|---|---|
| Home alert feed (signed in) | Home | Signed in, the feed silently fell back to the legacy `/alerts` list, hiding the v2 feed. | When signed in the v2 feed is the ONLY feed (`Source: GET /alerts/v2`); the legacy list is used only signed out and labelled honestly. | **Clicked live** — signed in, feed shows the TEST alerts (Rangareddy, Adilabad, Nagpur Dengue, each labelled TEST / "DEMO data only — not real 2026 cases"), note reads `Source: GET /alerts/v2`, no "v2 feed not live yet" anywhere. Screenshot 141. |
| Acknowledge | Alerts | Action buttons existed but a failed action could fake a local-only status change. | Status is saved on the server; the screen shows the server's status. | **Clicked live** — Pune Dengue, alert id 13: `new` → `acknowledged`, confirmed by fresh `GET /alerts/v2`. Screenshot 142 shows "Acknowledged". |
| Investigate | Alerts | "Investigating" collapsed into "active", so Investigate looked like it did nothing. | Investigating is its own status. | **Clicked live** — Adilabad Dengue, alert id 15: `new` → `investigating`, confirmed by fresh `GET /alerts/v2`. Screenshot 142 shows "Investigating". |
| Close | Alerts | As above — status could be faked locally. | Close asks for confirmation, then marks the alert resolved on the server. | **Clicked live** — Nagpur Dengue, alert id 14: clicked Close, confirmed `Close alert` in the dialog, `new` → `closed`, confirmed by fresh `GET /alerts/v2`; toast "Alert closed on the server." Screenshot 142 shows "Closed". |
| False alarm | Alerts | As above. | Same server-saved path as Close. | **Not clicked live in this run** — button visible next to Acknowledge/Close in screenshot 142; server path covered by `tests/test_alerts.py` (28 passed). |
| Send report | Report | The form had no working submit path (no `/clinic/reports/form` endpoint); no report id came back. | `POST /clinic/reports/form` accepts the form fields, resolves/registers the facility, generates `client_uuid`, defaults `is_test=true`; success shows the report id. | **Clicked live** — filed as "Verify Tester", PHC Verify, Pune, Dengue, 7 cases, week 2026-12-21, TEST ticked (default): "Report filed — reference 10. TEST report: labelled TEST, not shown in live views." Confirmed in the database: `clinic_reports` id 10, 7 cases, `is_test=true` (deleted again in cleanup). Screenshot 143. |
| Import CSV + TEST toggle | Admin | CSV import had no way to mark a test upload, so test rows would have polluted live data. | TEST toggle (default off) passes `is_test=true` to `POST /ingest`. | **Clicked live** — imported `admin_test_import.csv` (one Mumbai Dengue row, file itself marked `is_test=false`) with the TEST toggle ticked: "TEST upload: 1 rows added, 0 rejected. … TEST rows are labelled is_test=true and never appear in live views or alerts." Confirmed in the database: row id 9018, 2026-12-21, Maharashtra, Dengue, 4 cases, `is_test=true`. Screenshot 144. |
| Create user | Admin | User management was "not available" — no server endpoint. | Wired to `GET /auth/v2/users` + `POST /auth/v2/register` (admin only). | **Clicked live** — user list shows `admin@test.local`; created `verify-test@test.local` (viewer): "Created verify-test@test.local (viewer)." Confirmed via fresh `GET /auth/v2/users` (id 3). The test account was left in the sandbox database — see "Still open" below. |
| Sign in | Sign-in dialog | Login used legacy `POST /auth/login`. | Login uses `POST /auth/v2/login` (Postgres users table), legacy only as fallback; wrong password surfaces as 401 `Incorrect email or password.` | **Clicked live** — signed in as `admin@test.local` in the dialog; header shows `admin@test.local · admin` and Sign out; toast "Signed in as admin@test.local (admin)." Wrong password: **API level only** — `curl` returns HTTP 401 `{"detail":"Incorrect email or password."}`; not typed into the dialog in this run. |

## Other things checked live in this run (not button fixes, for the record)

- `npm run build` in `build/frontend`: exit 0 (`tsc -b && vite build`,
  2377 modules, built in ~10 s).
- `GET /trend?state=Maharashtra&disease=Dengue`: total 10,548; `/data-status` ok.
- Login via `curl` returns a JWT (247 chars) — sandbox-only test account.
- Admin import message, Report reference, and all alert statuses above
  were re-checked against the live backend/database, not just the screen.
- Phone 360×800: Home signed in, nav wraps to two rows, "Show whole
  India" is first and visible without scrolling, map is 496 px tall
  (not a thin band), feed shows the TEST alerts. Screenshot 146.

## Still open / not verified

- **Lab Cancel** and **False alarm** were not clicked live in this run
  (see table). Lab Cancel is code-present; False alarm shares the
  server-saved action path the other three actions proved live.
- **Island buttons** (Andaman & Nicobar, Lakshadweep) and **map zoom
  + / −** were not re-clicked in this run; the frontend agent clicked
  them live in its own run on 27 Dec 2026.
- **Week-slider fallback list** (`FALLBACK_STATES`) was not exercised —
  the boundary file loaded fine, so the fallback never triggered.
- **Test user left behind:** `verify-test@test.local` (viewer, id 3)
  still exists in the sandbox database. It is a sandbox-only test
  account, not demo data, so the cleanup script does not remove it.
  Delete it before handing the database to anyone, or keep it as the
  documented test viewer.
- **`/forecast2` on the free Render tier** still times out (known,
  unchanged by this fix — see MEMORY.md). Not re-tested here; the
  sandbox backend was not asked for a forecast in this run.
- **CORS note for local testing:** the sandbox backend only allows
  `http://127.0.0.1:5173` / `localhost:5173` (plus the Render frontend
  origin from env). A static test copy served on any other port
  (first tried: 4173) gets its fetches blocked by CORS and the login
  dialog stays open — that is the backend's allow-list working as
  configured, not a frontend bug. Serve the test copy on 5173.
- **Console noise:** one 401 (unauthenticated `GET /alerts/v2` before
  sign-in — expected, the v2 feed needs a login) and one 404 (district
  trend for Dangs, which the panel handles with the labelled state
  fallback). Neither is a user-facing error.
