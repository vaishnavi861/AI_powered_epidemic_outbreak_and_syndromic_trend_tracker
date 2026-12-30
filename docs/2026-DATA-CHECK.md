# 2026 data check — government portals, 27 December 2026

Checked live on **27 December 2026** (Asia/Calcutta, ~20:17 IST).
Question asked: get 2026 outbreak data from government portals and
build a 2026 forecast from it.

## Answer in one line

**No 2026 forecast was built. No public district-wise weekly
case-count file for 2026 exists on any government portal checked.
The only 2026 data that exists publicly is outbreak *events*
(IDSP weekly PDFs), state annual totals (NCVBDC), and a national
monthly total (WHO) — none of those can make a district forecast.**

The case series stays at **8,984 rows, newest date 13 June 2022**,
and the forecast stays as of **2022-06-13** (`hgb_outbreak_prob_v1`,
top forecast Morena ADD 0.1923). Nothing was invented, nothing was
merged into the case series, no zip was rebuilt.

## What was checked, portal by portal

### 1. NCDC / IDSP weekly outbreak reports — events only, newest W38 in our DB; W39–W41 exist but cannot be fetched

- NCDC listing page `https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php`
  — text fetch crawled **12 Dec 2026 19:54 UTC** lists 2026 weeks **1–38
  only**. Independent checks agree: ISAMID report **13 Dec 2026**
  ("NCDC listing still ends at week 38 (14–20 Sep) (UNCHANGED)") and
  indiairl check **15 Dec 2026** ("still listed Week 38 as the most
  recent 2026 report").
- Direct download still blocked: `curl` to
  `https://ncdc.mohfw.gov.in/uploads/weekly_outbreaks/2026/week39.pdf`
  returns **403 Forbidden** (27 Dec 2026). Direct NCDC PDF downloads
  have returned 403 throughout this project.
- **New lead found 27 Dec 2026:** the public GitHub repo
  `MACVXACE/silentstates` (created 12 Dec 2026, "Turns 145 Indian
  IDSP weekly outbreak PDFs (2024–26) into 7,006 page-linked rows")
  lists in its `data/manifest.csv` three further 2026 bulletins, on a
  **different host** — `idsp.mohfw.gov.in`, not `ncdc.mohfw.gov.in`:

  | Week | Cover dates | URL (verbatim from that manifest) | sha256 (from manifest) | Bytes / pages |
  |---|---|---|---|---|
  | 2026-W39 | 2026-09-21 / 2026-09-27 | `https://idsp.mohfw.gov.in/WriteReadData/l892s/83075107271796640199.pdf` | `642a68509a1f1258aead410239fb6bba69424717e98d54623253f9e2ea6f8814` | 1,180,960 / 22 |
  | 2026-W40 | 2026-09-28 / 2026-10-04 | `https://idsp.mohfw.gov.in/WriteReadData/l892s/55299354991796640257.pdf` | `2548c11903696a4c3109f1e77b0b15a9abe3cd80c7786e83a790de9a24da7a0b` | 1,233,742 / 21 |
  | 2026-W41 | 2026-10-05 / 2026-10-11 | `https://idsp.mohfw.gov.in/WriteReadData/l892s/68016536711796701868.pdf` | `292954089b60f00ebd75361a16141a9657a931f3bff7aa71eecaf6c539e9b078` | 1,449,061 / 22 |

  Row counts in that repo's parsed `outputs/outbreaks.csv`
  (7,006 rows total, 1,705 for 2026): **W39 44 rows, W40 40 rows,
  W41 41 rows — 125 rows in total**. Those counts are third-party
  parsed rows, not rows imported by this project, and were **not**
  copied into our database.
- Why W39–W41 were **not** imported here:
  - Direct `curl` to all three `idsp.mohfw.gov.in` URLs returns
    **403** (118-byte body, 27 Dec 2026).
  - Wayback availability API returns **no snapshot** (`{}`) for all
    three URLs, and Wayback CDX for
    `idsp.mohfw.gov.in/WriteReadData/l892s/*` returns nothing for
    them — so the project's Wayback fetcher has nothing to download.
    (For comparison, the NCDC-host `week39.pdf` URL also has no
    Wayback snapshot.)
  - `browser.open` on the W39 URL fails (DNS/timeout/connection
    refused) — the text-fetch route cannot read these PDFs either.
  - The sandbox PostgreSQL is currently down (`pg_isready`: no
    response), and rebuilding a database only to import
    third-party-parsed rows would be wrong provenance: our IDSP
    import is defined as parsing the **original NCDC/IDSP PDFs**,
    deduped by `(source_url, row_hash)`.
- Grain: these are **outbreak events** — one investigated outbreak
  per row (state, district, disease, cases, deaths, start date).
  Even if the three PDFs were downloaded tomorrow, they would add
  **125 event rows to `idsp_rows` only** and would **never** feed the
  forecast. They do not close the 2023–2026 case-count gap.
- Small discrepancy to note: SilentStates counts W36 44 / W37 46 /
  W38 43 rows, while our DB has W36 44 / W37 45 / W38 42. One row per
  week differs — most likely a parser boundary difference. It does
  not affect any forecast (events never feed it).
- Also checked: Dataful "Master Data: State, District and
  Disease-wise Cases and Death reported due to Outbreak of Diseases
  as per Weekly reports under IDSP" (`dataful.in/datasets/18514/`):
  **29,667 rows, 2009–2026, last updated 30 Nov 2026** — but its
  preview still ends at **2026-W38** (unique IDs up to
  `…/2026/38/1547`), and it is event rows only, same grain as IDSP.
  It adds nothing beyond W38 and is not a case-count series.

**IDSP status after this check:** 210 of 237 weeks imported,
8,695 rows, newest event week **2026-W38 (week starting 14 Sep
2026)** — unchanged. W39–W41 are now *known to exist with exact
URLs and sha256 above*, but unfetched; W42–W52 remain unverified
(no listing, no manifest entry found).

### 2. IHIP — login-only, verified again, no public CSV/API

- `https://ihip.mohfw.gov.in/idsp` — `curl` returns **302**
  (redirect, to the login flow) on 27 Dec 2026; `browser.open`
  fails (DNS/timeout). No public CSV, API or export endpoint was
  found in search or on the portal.
- Independent guide checked 2 Dec 2026 (clinemo.com, IHIP portal
  guide): "There is no public sign-up on the portal … only state
  and district administrators can request a new facility or user
  ID … your route in is the District Surveillance Officer (DSO)."
  The IHIP user manual (DSO, v9.9) likewise starts with a login
  page (username, password, CAPTCHA) at `https://ihip.nhp.gov.in/idsp/`.
- No login was attempted, no credentials were used, no bypass was
  tried. This is the correct behaviour: IHIP case counts are
  accessible only to authorised health officials.

### 3. NCVBDC dengue — state annual totals only, still stale to 28 Feb 2026

- Page `https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715`
  — search-index copy (crawled ~7 Dec 2026) still reads
  **"Provisional till 28th Feb. 2026"**, India **6,927 cases / 10
  deaths**; Maharashtra **786 / 0**; Telangana **230 / 0**; Tamil
  Nadu **2,873 / 1**. Direct `curl` returns **403** (27 Dec 2026).
  No newer update was found in search on 27 Dec 2026.
- Grain: **one total per state per year**. No district breakdown, no
  weekly or monthly breakdown. It cannot be turned into weekly
  district rows — splitting an annual state total into 52 weekly
  rows would be invented data.
- Newer state-level figures exist only in news reports, not in a
  downloadable government table (e.g. Tamil Nadu ~35,000 cases to
  November 2026 per official sources quoted by The Hindu, 13 Dec
  2026; Madhya Pradesh 3,824 cases 1 Jan–8 Dec 2026 per IHIP data
  quoted by Times of India, 11 Dec 2026; Puducherry ~1,950 cases to
  7 Dec 2026). Those are press-reported totals, not a dataset, and
  were not used.

### 4. data.gov.in / MoHFW / CBHI / Health Dynamics — no district weekly 2026 file

- `data.gov.in` search (27 Dec 2026) returns only old state-wise
  dengue resources (2018–2021, Rajya Sabha answers) and disease
  totals to 2011. **No district-wise weekly case-count dataset for
  2026 was found.** `api.data.gov.in` did not respond (`curl`
  exit 000).
- One useful new government source was found, but it is the wrong
  grain: Rajya Sabha Unstarred Q.1055, answered **28 July 2026**
  (`sansad.in/getFile/annex/271/AU1055_qv0E3r.pdf`): state-wise
  dengue cases/deaths 2023–2026 (till June). India total **2026
  (till June): 23,952 cases / 31 deaths** (2023: 19,097/46;
  2024: 32,403/95; 2025: 25,492/36). State × year only — no
  districts, no weeks. It confirms 2026 dengue was being counted
  by mid-year, but it cannot feed a district forecast.
- IndiaDiseaseWatch (Hugging Face `judicialmind/IndiaDiseaseWatch`)
  is **gated** (login + terms acceptance) and covers **April 2009–
  March 2022 only** — no 2026 data in it.
- No 2024–2026 district-wise weekly case counts for dengue, ADD,
  cholera, malaria, chikungunya or AES were found on any of these
  portals.

### 5. WHO SEARO bulletins — national monthly only, November still missing

- WHO South-East Asia 25th Epidemiological Bulletin of 2026,
  dated **17 Dec 2026** (covering 30 Nov–13 Dec): India
  **33,864 dengue cases in October 2026** (+44% vs 23,470 in
  September), cumulative **1,04,004 to October 2026** vs 91,015 in
  the same period of 2025. **November figures "are not made
  publicly available yet" as of 15 Dec 2026.** Reported in
  multiple outlets 22 Dec 2026 (MapMyTimes, iwnnews,
  worldwirednews) — no newer WHO bulletin with India's November
  number was found on 27 Dec 2026.
- Grain: **national, monthly**. No districts, no weeks. Context
  only — it can sanity-check a forecast, never build one.

## Decision

| Option considered | Verdict |
|---|---|
| Build a 2026 district forecast from IDSP W39–W41 events | **No.** Events are not case counts; the PDFs cannot even be fetched (403, no Wayback snapshot). |
| Build it from NCVBDC annual state totals | **No.** Annual, state-level, stale to Feb 2026. Splitting into weeks/districts would be invented data. |
| Build it from WHO national monthly totals | **No.** National, monthly, November missing. |
| Build it from Rajya Sabha Q.1055 state annual totals | **No.** State × year only. |
| Build it from news-reported state totals (TN ~35,000, MP 3,824) | **No.** Press-reported totals, not a dataset, no weeks/districts. |
| Build it from SilentStates' parsed CSV | **No.** Third-party parse, not the original PDFs; and still event rows, wrong grain. Its W39–W41 URLs/sha256 are recorded above for a future direct fetch. |
| Build it from an IHIP export | **Yes — but only when the export exists.** It does not exist yet. See next step. |

**No forecast was built. No file was loaded. No zip was rebuilt.**
`scripts/precompute_forecast.py` was not run, because there is no
new case data to train on.

## Exact next step — what she still needs from a health officer

Only one thing unlocks a real 2026 forecast: an **IHIP export of
weekly district-wise case counts, 2023–2026**, from a district
surveillance officer (DSO) / state IDSP cell, via HOD sir's
introduction. Full steps, file format (same columns as
`data/epiclim_clean.csv`), the copy-paste request letter, and the
load/retrain/check commands are in
[`docs/GET-2026-PREDICTION.md`](GET-2026-PREDICTION.md) — this
check does not change any of it.

When the PDFs for IDSP 2026-W39–W41 become fetchable (a Wayback
snapshot appears, or a browser download on her laptop), import them
with the existing fetcher — add the three exact URLs above to
`data/idsp_known_urls.json` and run
`python scripts/idsp_auto_fetch.py --backfill` — and expect
**~125 new event rows** (44 + 40 + 41). That extends outbreak
awareness to week starting 5 Oct 2026. It still will not make a
2026 forecast.

## Sources accessed 27 Dec 2026

- NCDC Weekly Outbreaks listing — https://ncdc.mohfw.gov.in/includes/WeeklyOutbreaks.php (crawl 12 Dec 2026)
- SilentStates manifest + parsed rows — https://github.com/MACVXACE/silentstates (data/manifest.csv, outputs/outbreaks.csv; 145 bulletins, 7,006 rows)
- ISAMID report 13/12/2026 — https://infectionindia.com/india-south-asia-microbiology-and-infectious-disease-report-isamid-13-12-2026/
- IHIP portal — https://ihip.mohfw.gov.in/idsp (curl 302); IHIP guide — https://www.clinemo.com/health-portals/ihip-portal (checked 2 Dec 2026)
- NCVBDC dengue table — https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715 (search-index copy; direct curl 403)
- WHO SEARO 25th Epidemiological Bulletin, 17 Dec 2026 (via MapMyTimes 22 Dec 2026) — https://mapmytimes.com/articles/opinion-who-drought-dengue-signals-timely-public-data-22-december-2026
- Rajya Sabha Q.1055, 28 Jul 2026 — https://sansad.in/getFile/annex/271/AU1055_qv0E3r.pdf?source=pqars
- Dataful IDSP master data — https://dataful.in/datasets/18514/ (29,667 rows, last updated 30 Nov 2026)
- data.gov.in — search 27 Dec 2026; api.data.gov.in no response
