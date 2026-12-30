"""Tests for POST /clinic/reports/form (Dec 2026 fix).

The Report screen posts human form fields (reporter_name,
facility, district, state, disease, week, cases, deaths) — the
old /clinic/reports endpoint required facility_id / report_date
/ client_uuid, so every form submit failed 422 and the report
was silently queued instead of filed. The /form endpoint
resolves the facility, generates the client_uuid server-side,
and files through the same submit_report() rules.

In-memory store only — no Postgres, no server, nothing sent.
"""

import os
import sys

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from clinic import MemoryClinicStore, make_clinic_router  # noqa: E402


@pytest.fixture()
def client():
    app = FastAPI()
    app.include_router(make_clinic_router(MemoryClinicStore()))
    return TestClient(app)


def _body(**over):
    body = {
        "reporter_name": "Test Reporter",
        "facility": "PHC Test Pune",
        "district": "Pune",
        "state": "Maharashtra",
        "disease": "Dengue",
        "week": "2026-12-21",
        "cases": 7,
        "deaths": 0,
    }
    body.update(over)
    return body


def test_form_files_a_test_report_by_default(client):
    res = client.post("/clinic/reports/form", json=_body())
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["id"] == 1
    assert data["is_test"] is True
    assert data["facility"] == "PHC Test Pune"
    assert data["district"] == "Pune"
    assert data["cases"] == 7
    assert data["client_uuid"]  # generated server-side


def test_form_live_report_when_unticked(client):
    res = client.post("/clinic/reports/form", json=_body(is_test=False))
    assert res.status_code == 201, res.text
    assert res.json()["is_test"] is False


def test_form_rejects_deaths_above_cases(client):
    res = client.post("/clinic/reports/form", json=_body(cases=1, deaths=5))
    assert res.status_code == 422
    assert "deaths cannot exceed cases" in res.text


def test_form_rejects_missing_fields(client):
    res = client.post("/clinic/reports/form", json=_body(reporter_name=""))
    assert res.status_code == 422
    res = client.post("/clinic/reports/form", json=_body(facility=""))
    assert res.status_code == 422
    res = client.post("/clinic/reports/form", json=_body(cases=-1))
    assert res.status_code == 422


def test_form_report_is_listed(client):
    client.post("/clinic/reports/form", json=_body())
    res = client.get("/clinic/reports")
    assert res.status_code == 200
    assert res.json()["count"] == 1
    assert res.json()["reports"][0]["is_test"] is True
