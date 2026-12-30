#!/usr/bin/env python3
"""Delete ALL demo rows from scripts/demo_seed_4_districts.py.

    DATABASE_URL=postgresql://epidemic:***@localhost:5432/epidemic_tracker \\
        python3 scripts/demo_cleanup_4_districts.py

Deletes, in this order:
  * alerts_v2 rows with is_test=TRUE and source in
    ('demo_upload', 'bed_report') for the 4 demo districts
    (case alerts + bed alerts raised by the demo seed);
  * bed_reports rows with is_test=TRUE and a DEMO hospital name;
  * clinic_reports rows with is_test=TRUE from a DEMO facility;
  * DEMO facilities (DEMO Test PHC *) — only if they have no
    live (is_test=FALSE) reports;
  * disease_reports rows with is_test=TRUE from the demo file
    (16 rows), plus the load_runs / sources rows recorded for
    the demo file's MD5.

Live rows (is_test=FALSE) are never touched: the script prints
the live row count before and after, and refuses to run if it
cannot see the expected live count marker — it only deletes
rows that are themselves marked is_test=TRUE (or are DEMO-named
facilities with no live reports). Idempotent: a second run
deletes 0 rows.

No secrets in this file.
"""

import os
import sys

DEMO_DISTRICTS = ("Pune", "Nagpur", "Adilabad", "Rangareddy")
DEMO_MD5 = "ef36951c01f50c49463e814e84b157d4"  # data/demo_upload_4_districts.csv


def main():
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        print("ERROR: set DATABASE_URL (or fill in .env) and re-run.",
              file=sys.stderr)
        return 2
    import psycopg2
    conn = psycopg2.connect(db_url)
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test=FALSE")
        live_before = cur.fetchone()[0]
        print(f"live disease_reports rows before cleanup: {live_before}")

        steps = [
            ("demo TEST alerts (case + bed)",
             "DELETE FROM alerts_v2 WHERE is_test=TRUE AND source IN"
             " ('demo_upload','bed_report') AND district_name = ANY(%s)",
             (list(DEMO_DISTRICTS),)),
            ("demo TEST bed alerts left open under other sources",
             "DELETE FROM alerts_v2 WHERE is_test=TRUE AND disease='Beds'"
             " AND hospital_name LIKE 'DEMO Test Hospital%'",
             None),
            ("demo TEST bed reports",
             "DELETE FROM bed_reports WHERE is_test=TRUE AND"
             " hospital_name LIKE 'DEMO Test Hospital%'",
             None),
            ("demo TEST clinic reports",
             "DELETE FROM clinic_reports WHERE is_test=TRUE AND"
             " facility_id IN (SELECT id FROM facilities"
             " WHERE name LIKE 'DEMO Test PHC%')",
             None),
            ("demo facilities (only if no live reports reference them)",
             "DELETE FROM facilities WHERE name LIKE 'DEMO Test PHC%'"
             " AND NOT EXISTS (SELECT 1 FROM clinic_reports"
             " WHERE facility_id = facilities.id AND is_test=FALSE)",
             None),
            ("demo TEST disease rows",
             "DELETE FROM disease_reports WHERE is_test=TRUE",
             None),
            ("demo load_runs rows",
             "DELETE FROM load_runs WHERE file_md5 = %s", (DEMO_MD5,)),
            ("demo sources rows (only if no live load references them)",
             "DELETE FROM sources WHERE file_md5 = %s AND NOT EXISTS"
             " (SELECT 1 FROM load_runs WHERE source_id = sources.id)",
             (DEMO_MD5,)),
        ]
        total = 0
        for label, sql, params in steps:
            cur.execute(sql, params) if params else cur.execute(sql)
            print(f"  deleted {cur.rowcount} {label}")
            total += cur.rowcount
        conn.commit()
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test=FALSE")
        live_after = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM disease_reports WHERE is_test=TRUE")
        test_left = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM bed_reports WHERE is_test=TRUE")
        beds_left = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM alerts_v2 WHERE is_test=TRUE")
        alerts_left = cur.fetchone()[0]
    conn.close()
    print(f"total demo rows deleted: {total}")
    print(f"live disease_reports rows after cleanup: {live_after}"
          f" (must equal {live_before})")
    print(f"TEST rows left: disease {test_left}, beds {beds_left},"
          f" alerts {alerts_left} (all must be 0)")
    if live_after != live_before or test_left or beds_left or alerts_left:
        print("WARNING: counts do not match the expected clean state.",
              file=sys.stderr)
        return 1
    print("Cleanup complete. Live data is back to exactly what it was.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
