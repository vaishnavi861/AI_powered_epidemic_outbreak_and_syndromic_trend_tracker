"""Fresh STATE-WISE dengue layer (30 Dec 2026).

Source: NCVBDC "Dengue Situation in India" state table, verified
30 Dec 2026 against
https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&linkid=431&lid=3715
(page crawl 5 Dec 2026). Years 2021-2026; 2026 is PROVISIONAL till
28 Feb 2026. India total 2026: 6,927 cases / 10 deaths. State rows
sum exactly to the page's Total row for every year (checked in
tests). West Bengal 2025-2026 and Ladakh all years are blank on the
source page — kept as null ("not reported"), never zero-filled.

HONESTY RULE: this is STATE ANNUAL data. It is never mixed into the
district weekly case series (EpiClim, newest 13 Jun 2022) and never
feeds the district forecast model. District weekly forecast still
needs an IHIP export. The CSV ships inside build/backend/data/ so
the Render backend image (which copies only build/backend/) has it;
an identical copy is at data/state_dengue_ncvbdc.csv in the repo.
"""

import csv
from pathlib import Path

SOURCE_NAME = "NCVBDC — Dengue Situation in India (MoHFW)"
SOURCE_URL = ("https://ncvbdc.mohfw.gov.in/index4.php?"
              "lang=1&level=0&linkid=431&lid=3715")
FETCHED_DATE = "2026-12-30"
PROVISIONAL_NOTE = "2026 figures are provisional till 28 Feb 2026."
NOTE = ("State annual data — not district data and not weekly data. "
        "It does not feed the district forecast. District weekly "
        "forecast still needs an IHIP export.")

_CSV = Path(__file__).resolve().parent / "data" / "state_dengue_ncvbdc.csv"
_cache = None


def _int_or_none(v):
    v = (v or "").strip()
    return int(v) if v else None


def load_rows():
    global _cache
    if _cache is None:
        with _CSV.open(newline="", encoding="utf-8") as f:
            _cache = [{
                "state_ut": r["state_ut"],
                "year": int(r["year"]),
                "cases": _int_or_none(r["cases"]),
                "deaths": _int_or_none(r["deaths"]),
                "provisional": r["provisional"] == "true",
                "note": r["note"],
            } for r in csv.DictReader(f)]
    return _cache


def payload():
    rows = load_rows()
    years = sorted({r["year"] for r in rows})
    totals = []
    for y in years:
        yr = [r for r in rows if r["year"] == y]
        totals.append({
            "year": y,
            "cases": sum(r["cases"] or 0 for r in yr),
            "deaths": sum(r["deaths"] or 0 for r in yr),
            "provisional": y == max(years),
            "states_reporting": sum(1 for r in yr if r["cases"] is not None),
        })
    states = []
    for state in sorted({r["state_ut"] for r in rows}):
        by_year = {r["year"]: r for r in rows if r["state_ut"] == state}
        states.append({
            "state_ut": state,
            "years": [{"year": y, "cases": by_year[y]["cases"],
                       "deaths": by_year[y]["deaths"],
                       "provisional": by_year[y]["provisional"]}
                      for y in years],
        })
    def top(year, n=5):
        ranked = sorted(
            (r for r in rows if r["year"] == year and r["cases"] is not None),
            key=lambda r: r["cases"], reverse=True)[:n]
        return [{"state_ut": r["state_ut"], "cases": r["cases"],
                 "deaths": r["deaths"]} for r in ranked]
    return {
        "status": "ok",
        "disease": "Dengue",
        "level": "state-annual",
        "source": SOURCE_NAME,
        "source_url": SOURCE_URL,
        "fetched_date": FETCHED_DATE,
        "provisional_note": PROVISIONAL_NOTE,
        "note": NOTE,
        "years": years,
        "india_totals": totals,
        "top_states_2025": top(2025),
        "top_states_2026_provisional": top(2026),
        "states": states,
    }
