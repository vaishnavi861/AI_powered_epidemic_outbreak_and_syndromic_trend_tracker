"""Tests for the 4-district DEMO pack (scripts/demo_seed_4_districts.py).

Pure-function level only — no database, no server, no SMS sent.
The live end-to-end run (fresh Postgres, 16 TEST rows, 12 alerts,
idempotent re-run, cleanup back to 8,984 live rows) is recorded in
docs/DEMO-UPLOAD.md; these tests guard the numbers the seed uses.
"""

import csv
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # backend
sys.path.insert(0, str(REPO))  # repo root, for db.load
DEMO_CSV = REPO / "data" / "demo_upload_4_districts.csv"

from alerts_engine import evaluate_bed_trigger  # noqa: E402
from db.load import compute_flags, read_and_validate  # noqa: E402

# district -> (weekly cases, hospital, total beds, free-bed series,
#              expected bed alert levels per report)
DEMO = {
    "Pune": ([10, 12, 68, 78], "DEMO Test Hospital Pune", 100, [40, 15, 8],
             [None, "Warning", "Urgent"]),
    "Nagpur": ([8, 10, 58, 66], "DEMO Test Hospital Nagpur", 80, [32, 14, 6],
               [None, "Warning", "Urgent"]),
    "Adilabad": ([9, 11, 62, 70], "DEMO Test Hospital Adilabad", 80,
                 [28, 11, 5], [None, "Warning", "Urgent"]),
    "Rangareddy": ([8, 9, 55, 64], "DEMO Test Hospital Rangareddy", 100,
                   [42, 16, 9], [None, "Warning", "Urgent"]),
}


def _series():
    series = {}
    with open(DEMO_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            series.setdefault(row["district"], []).append(int(row["cases"]))
    return series


def test_demo_csv_is_16_test_rows():
    records, errors = read_and_validate(str(DEMO_CSV))
    assert errors == []
    assert len(records) == 16
    assert all(r["is_test"] for r in records)
    assert {r["district"] for r in records} == set(DEMO)
    assert all(r["disease"] == "Dengue" for r in records)
    assert sum(r["cases"] for r in records) == 598


def test_demo_csv_weeks_are_mondays_in_dec_2026():
    records, _ = read_and_validate(str(DEMO_CSV))
    dates = sorted({r["date"].isoformat() for r in records})
    assert dates == ["2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21"]
    assert all(r["date"].weekday() == 0 for r in records)


def test_demo_surge_fires_for_all_four_districts():
    series = _series()
    for district, (cases, *_rest) in DEMO.items():
        assert series[district] == cases
        prior_mean = sum(cases[:3]) / 3
        threshold = round(2 * prior_mean, 1)
        assert cases[3] > threshold, district
        assert cases[3] >= 50, district  # fixed Urgent count


def test_demo_bed_triggers_fire_warning_then_urgent():
    for district, (_cases, hospital, total, free_series, expected) in DEMO.items():
        state = "Maharashtra" if district in ("Pune", "Nagpur") else "Telangana"
        prev = None
        for free, want in zip(free_series, expected):
            got = evaluate_bed_trigger(
                total, free, prev_free_beds=prev,
                prev_reported_at="2026-12-25T09:00" if prev is not None else None,
                hospital_name=hospital, district_name=district,
                state_ut=state, reported_at="2026-12-27T09:00")
            assert got["level"] == want, (district, free, got)
            assert "TEST" not in got["reason"]  # seed adds the TEST prefix
            prev = free


def test_demo_rows_are_not_dropped_by_loader_flags():
    # The loader's outlier flag needs >10x the 52-week median; with
    # only 3 earlier demo weeks per district the demo surge weeks do
    # NOT trip it (e.g. Pune 78 vs median 12 -> 78 < 120). The surge
    # is judged by the ALERT rule (2x prior mean), not the loader
    # flag — and either way the loader never drops rows.
    records, _ = read_and_validate(str(DEMO_CSV))
    stats = compute_flags(records)
    assert stats["outliers"] == 0
    assert all(r["review_status"] == "ok" for r in records)
    assert len(records) == 16
