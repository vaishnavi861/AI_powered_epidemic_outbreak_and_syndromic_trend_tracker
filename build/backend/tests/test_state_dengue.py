"""Fresh state-wise dengue tests (30 Dec 2026). Pure CSV payload —
no Postgres needed. Values verified against NCVBDC page Total row."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from state_dengue import load_rows, payload  # noqa: E402

# NCVBDC page "Total" row, verified 30 Dec 2026.
PAGE_TOTALS = {
    2021: (193245, 346), 2022: (233251, 303), 2023: (289235, 485),
    2024: (233519, 297), 2025: (121824, 131), 2026: (6927, 10),
}


def test_totals_match_ncvbdc_page():
    p = payload()
    for t in p["india_totals"]:
        assert (t["cases"], t["deaths"]) == PAGE_TOTALS[t["year"]], t


def test_provisional_and_honest_labelling():
    p = payload()
    assert p["level"] == "state-annual"
    assert "provisional till 28 Feb 2026" in p["provisional_note"]
    assert "not district" in p["note"] and "IHIP" in p["note"]
    assert p["india_totals"][-1]["provisional"] is True
    assert all(not t["provisional"] for t in p["india_totals"][:-1])
    assert "ncvbdc.mohfw.gov.in" in p["source_url"]


def test_not_reported_is_null_never_zero():
    rows = {(r["state_ut"], r["year"]): r for r in load_rows()}
    assert rows[("West Bengal", 2025)]["cases"] is None
    assert rows[("West Bengal", 2026)]["cases"] is None
    assert rows[("Ladakh", 2026)]["cases"] is None
    assert rows[("Maharashtra", 2026)]["cases"] == 786
    assert rows[("Telangana", 2025)]["cases"] == 8412


def test_top_states():
    p = payload()
    assert p["top_states_2025"][0] == {
        "state_ut": "Tamil Nadu", "cases": 23407, "deaths": 12}
    assert p["top_states_2026_provisional"][0]["state_ut"] == "Tamil Nadu"
    assert p["top_states_2026_provisional"][0]["cases"] == 2873
