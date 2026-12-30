#!/usr/bin/env python3
"""DEMO seed — 4 TEST districts: Pune, Nagpur (Maharashtra),
Adilabad, Rangareddy (Telangana). Dengue surge demo only.

Run against a database that already has the real data loaded
(8,984 live rows) — the demo NEVER touches live rows:

    DATABASE_URL=postgresql://epidemic:***@localhost:5432/epidemic_tracker \\
        python3 scripts/demo_seed_4_districts.py

What it does, in order (everything labelled TEST):
  1. Loads data/demo_upload_4_districts.csv with
     db/load.py --allow-test --accept-new-version — 16 rows,
     is_test=true. The loader is idempotent: a second run prints
     "Already loaded" and loads nothing twice.
  2. Creates one DEMO facility per district and one TEST clinic
     report per district (latest demo week, 2026-12-21), with a
     fixed client_uuid — re-running replays it, never duplicates it.
  3. Computes the weekly surge from the demo file itself
     (latest week vs 2x the mean of the 3 earlier demo weeks,
     and the fixed Urgent count of 50) and upserts ONE open TEST
     Urgent alert per district via alerts_engine.upsert_alert —
     the same function the clinic-alert path uses. A repeat run
     updates the open alert, never creates a second one.
  4. Inserts 3 TEST bed reports per DEMO hospital (12 rows) via
     bed_reports.PostgresBedStore, evaluates each one with
     alerts_engine.evaluate_bed_trigger — the exact function the
     POST /api/v2/bed-reports router uses — and upserts the bed
     alerts it fires (Warning on a >50% drop, Urgent below 10%).
  5. Renders the SMS + email for every Urgent TEST alert through
     sms_provider in TEST MODE (is_test=True, SMS_TEST_MODE
     default on) to ONE fictional recipient,
     demo-officer@example.test / +919999999999, and prints each
     message verbatim. Nothing is sent to a real phone or inbox.

Why the case alert is raised by this script, stated plainly:
TEST weekly rows are deliberately excluded from the live alert
check (v_disease_reports_live filters is_test = FALSE), so
uploading the demo CSV alone cannot fire a live alert — that is
the safety rule that keeps demo data out of real alerts. The
demo alert is therefore raised here, from the same demo numbers,
through the same upsert_alert code path, and is always labelled
TEST. The bed alerts ARE fired automatically by the bed-report
trigger evaluation, the same code the router runs.

Cleanup (removes every demo row, live data untouched):
    python3 scripts/demo_cleanup_4_districts.py
or see docs/DEMO-UPLOAD.md for the exact SQL.

No secrets in this file. No real SMS/email is ever sent here.
"""

import csv
import os
import subprocess
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "build" / "backend"))

DEMO_CSV = REPO_ROOT / "data" / "demo_upload_4_districts.csv"
if not DEMO_CSV.exists():
    # data/*.csv is git-ignored (the real data file is never committed),
    # so the committed copy in docs/demo/ is the fallback.
    DEMO_CSV = REPO_ROOT / "docs" / "demo" / "demo_upload_4_districts.csv"
LATEST_WEEK = "2026-12-21"
URGENT_FIXED_COUNT = 50  # clinic rule: >= 50 cases in a day/week -> Urgent

# district -> (state, demo weekly cases, hospital, total beds, free-bed series)
DEMO = {
    "Pune": ("Maharashtra", [10, 12, 68, 78],
             "DEMO Test Hospital Pune", 100, [40, 15, 8]),
    "Nagpur": ("Maharashtra", [8, 10, 58, 66],
               "DEMO Test Hospital Nagpur", 80, [32, 14, 6]),
    "Adilabad": ("Telangana", [9, 11, 62, 70],
                 "DEMO Test Hospital Adilabad", 80, [28, 11, 5]),
    "Rangareddy": ("Telangana", [8, 9, 55, 64],
                   "DEMO Test Hospital Rangareddy", 100, [42, 16, 9]),
}
BED_DATES = ["2026-12-25T09:00:00+00:00", "2026-12-26T09:00:00+00:00",
             "2026-12-27T09:00:00+00:00"]
DEMO_RECIPIENT = {"phone": "+919999999999", "name": "DEMO Officer",
                  "email": "demo-officer@example.test", "role": "district_officer",
                  "consent": True, "verified": True, "opted_out": False}


def load_demo_csv(db_url):
    """Step 1 — load the 16 TEST rows via the real loader."""
    print("== 1. Loading demo CSV (TEST rows only) ==")
    cmd = [sys.executable, str(REPO_ROOT / "db" / "load.py"),
           "--db", db_url, "--file", str(DEMO_CSV),
           "--allow-test", "--accept-new-version"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout, end="")
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        raise SystemExit(f"db/load.py failed (exit {r.returncode})")


def read_demo_series():
    series = {}
    with open(DEMO_CSV, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            series.setdefault(row["district"], []).append(
                (row["date"], int(row["cases"])))
    for dist in series:
        series[dist].sort()
    return series


def main():
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("ERROR: set DATABASE_URL (or fill in .env) and re-run.",
              file=sys.stderr)
        return 2
    os.environ["SMS_TEST_MODE"] = "true"  # demo: never send, whatever .env says
    import psycopg2
    from alerts_engine import (PostgresAlertStore, evaluate_bed_trigger,
                               upsert_alert)
    from bed_reports import PostgresBedStore, validate_bed_report_input
    from email_provider import send_alert_email
    from sms_provider import (InMemoryOutbox, SendingConfig,
                              bed_template_id_for,
                              send_alert_sms, template_id_for)

    load_demo_csv(db_url)
    series = read_demo_series()

    conn = psycopg2.connect(db_url)
    alert_store = PostgresAlertStore(conn)
    bed_store = PostgresBedStore(db_url)
    outbox = InMemoryOutbox()
    config = SendingConfig.from_env()

    # -- Step 2 + 3: TEST clinic reports + TEST Urgent case alerts --
    print("== 2. TEST clinic reports + surge alerts ==")
    case_alerts = []
    with conn.cursor() as cur:
        for district, (state, _cases, _hosp, _tot, _free) in DEMO.items():
            cur.execute(
                "SELECT id FROM districts WHERE lower(state_ut)=lower(%s)"
                " AND lower(district_original)=lower(%s)",
                (state, district))
            row = cur.fetchone()
            if row is None:
                raise SystemExit(f"district not in DB: {district}, {state}")
            district_id = row[0]
            facility = f"DEMO Test PHC {district}"
            # No unique constraint on facilities.name, so select first —
            # a blind INSERT would duplicate the facility on re-run.
            cur.execute("SELECT id FROM facilities WHERE name=%s",
                        (facility,))
            frow = cur.fetchone()
            if frow is None:
                cur.execute(
                    "INSERT INTO facilities (name, facility_type, district_id,"
                    " state_ut) VALUES (%s, 'PHC', %s, %s) RETURNING id",
                    (facility, district_id, state))
                facility_id = cur.fetchone()[0]
            else:
                facility_id = frow[0]
            weeks = series[district]
            latest_cases = weeks[-1][1]
            client_uuid = str(uuid.uuid5(
                uuid.NAMESPACE_DNS,
                f"demo-4-districts-{district}-2026-12-21"))
            cur.execute(
                "INSERT INTO clinic_reports (facility_id, reported_by,"
                " report_date, disease, cases, deaths, is_zero_report,"
                " is_test, client_uuid) VALUES (%s, 'DEMO clinic',"
                " '2026-12-21', 'Dengue', %s, 0, FALSE, TRUE, %s)"
                " ON CONFLICT (client_uuid) DO NOTHING",
                (facility_id, latest_cases, client_uuid))
            print(f"  clinic report: {district} Dengue {latest_cases} cases"
                  f" on 2026-12-21 (TEST, facility {facility_id})"
                  f" — {'inserted' if cur.rowcount else 'already present'}")
            # Surge rule, computed from the demo file itself.
            prior = [c for _d, c in weeks[:-1]]
            prior_mean = sum(prior) / len(prior)
            threshold = round(2 * prior_mean, 1)
            reason = (
                f"TEST: Dengue in {district}, {state}, reached {latest_cases}"
                f" cases in the week of 2026-12-21, above the threshold of"
                f" {threshold} (2x the prior-3-week demo average of"
                f" {prior_mean:.1f}: {', '.join(str(c) for c in prior)} cases)"
                f" and above the fixed Urgent count of {URGENT_FIXED_COUNT}."
                f" DEMO data only — not real 2026 cases.")
            counts = {"cases_today": latest_cases, "threshold": threshold,
                      "prior_3w_avg": round(prior_mean, 1),
                      "prior_3w_cases": prior, "latest_week": LATEST_WEEK,
                      "demo_weeks": [c for _d, c in weeks]}
            alert, created = upsert_alert(
                alert_store, district_id, district, state, "Dengue",
                LATEST_WEEK, LATEST_WEEK, "Urgent", reason, counts,
                LATEST_WEEK, "demo_upload", is_test=True,
                actor="demo-seed-4-districts")
            conn.commit()
            case_alerts.append(alert)
            print(f"  alert: id={alert['id']} {district} Dengue Urgent"
                  f" status={alert['status']} created={created}")
            print(f"    reason: {reason}")

    # -- Step 4: TEST bed reports + automatic bed alerts --
    print("== 3. TEST bed reports (automatic bed alerts) ==")
    bed_alerts = []
    for district, (state, _cases, hospital, total, free_series) in DEMO.items():
        district_id = bed_store.resolve_district(state, district)
        prev = None
        for reported_at, free in zip(BED_DATES, free_series):
            raw = {"hospital_name": hospital, "district": district,
                   "state": state, "total_beds": total, "free_beds": free,
                   "reported_at": reported_at,
                   "reported_by": "DEMO hospital", "is_test": True}
            cleaned, errors = validate_bed_report_input(raw)
            assert not errors, errors
            day = reported_at[:10]
            if bed_store.has_report_same_day(hospital, district_id, day, True):
                print(f"  bed report already present: {hospital} {day}"
                      f" {free} free of {total} — skipped")
            else:
                bed_store.insert_report(cleaned, district_id, False)
                print(f"  bed report: {hospital}, {district}, {free} free"
                      f" of {total} ({round(free / total * 100, 1)}%),"
                      f" reported {reported_at}")
            # Evaluate the trigger for THIS report, using the report
            # before it (same code the router runs).
            before = None
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT free_beds, reported_at FROM bed_reports"
                    " WHERE lower(hospital_name)=lower(%s) AND district_id=%s"
                    " AND reported_at < %s AND is_test=TRUE"
                    " ORDER BY reported_at DESC LIMIT 1",
                    (hospital, district_id, reported_at))
                brow = cur.fetchone()
                before = ({"free_beds": brow[0], "reported_at": brow[1]}
                          if brow else None)
            trig = evaluate_bed_trigger(
                total, free,
                prev_free_beds=before["free_beds"] if before else None,
                prev_reported_at=before["reported_at"] if before else None,
                hospital_name=hospital, district_name=district,
                state_ut=state, reported_at=reported_at)
            if trig["level"] is None:
                print(f"    -> no alert (first report, nothing to compare)")
                continue
            reason = "TEST: " + trig["reason"] + " TEST data only."
            alert, created = upsert_alert(
                alert_store, district_id, district, state, "Beds", day, day,
                trig["level"], reason, trig["counts"], day, "bed_report",
                is_test=True, actor="demo-seed-4-districts",
                hospital_name=hospital)
            conn.commit()
            bed_alerts.append(alert)
            print(f"    -> bed alert: id={alert['id']} {trig['level']}"
                  f" status={alert['status']} created={created}")
            print(f"       reason: {reason}")

    # -- Step 5: render the Urgent messages in TEST MODE (logged only) --
    print("== 4. TEST alert messages (logged only, nothing sent) ==")
    for alert in case_alerts + bed_alerts:
        if alert["level"] != "Urgent":
            continue
        a = dict(alert)
        a["counts_json"] = alert.get("counts_json") or {}
        if a["disease"] == "Beds":
            sms = send_alert_sms(a, [DEMO_RECIPIENT],
                                 bed_template_id_for("Urgent"),
                                 outbox=outbox, config=config)
            emails = send_alert_email(a, [DEMO_RECIPIENT["email"]],
                                      outbox=outbox)
        else:
            sms = send_alert_sms(a, [DEMO_RECIPIENT],
                                 template_id_for("Urgent"),
                                 outbox=outbox, config=config)
            emails = send_alert_email(a, [DEMO_RECIPIENT["email"]],
                                      outbox=outbox)
        print(f"  --- Urgent alert id={a['id']} {a['district_name']}"
              f" {a['disease']} ---")
        for rec in sms:
            print(f"  SMS (TEST, to DEMO recipient only): {rec['body']}")
            print(f"    status={rec['status']} note={rec.get('note')}")
        for rec in emails:
            print(f"  EMAIL (TEST, logged only): {rec.get('subject', '')}")
            print(f"    status={rec['status']} note={rec.get('note')}")

    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test=FALSE")
        live = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test=TRUE")
        test_rows = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM bed_reports WHERE is_test=TRUE")
        test_beds = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM alerts_v2 WHERE is_test=TRUE"
                    " AND status IN ('new','acknowledged','investigating')")
        open_test = cur.fetchone()[0]
    conn.close()
    print("== Summary ==")
    print(f"  live disease_reports rows (must stay 8,984): {live}")
    print(f"  TEST disease_reports rows: {test_rows} (16 expected)")
    print(f"  TEST bed_reports rows: {test_beds} (12 expected)")
    print(f"  open TEST alerts: {open_test} (12 expected:"
          f" 4 case Urgent + 4 bed Warning + 4 bed Urgent)")
    print("  DEMO complete. Nothing was sent to a real phone or inbox.")
    print("  Cleanup: python3 scripts/demo_cleanup_4_districts.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
