"""Stage 4 — alerts API router (FastAPI APIRouter).

Wiring (for the coordinator — do NOT edit main.py here):
    from alerts_api import create_alerts_router
    app.include_router(create_alerts_router(store, outbox, config))

``store`` is an alerts_engine store (InMemoryAlertStore by
default; PostgresAlertStore when Postgres is live). ``outbox``
is an sms_provider InMemoryOutbox. ``config`` is a
sms_provider.SendingConfig (defaults: not paused, Rs 500/day
cap, 5 SMS/day/recipient).

Auth — PLACEHOLDER, coordinator wires real auth:
-----------------------------------------------
``get_caller`` below is a stub dependency. It returns a caller
dict {role, district, state, username} from query parameters
(role/district/state) ONLY so the router and its role-scope
logic can be tested without a token. The coordinator MUST
replace it with the real auth dependency (auth.py:
require_permission / the decoded JWT — sub, role, state,
district) before this serves real users. Until then the router
refuses nothing on its own except the admin-only rules
endpoints, which require role == "admin" as passed by the
dependency. DO NOT ship with the query-param caller.

Role scope (enforced here, on the caller's district):
* admin — all alerts.
* state_officer — their state's alerts.
* district_officer — only their district's alerts.
* viewer — read-only, scoped like a district officer when a
  district is known.

Endpoints:
    GET  /alerts/v2                     list (filters + role scope)
    POST /alerts/v2/{id}/acknowledge
    POST /alerts/v2/{id}/investigate
    POST /alerts/v2/{id}/close
    POST /alerts/v2/{id}/false-alarm
    GET  /alerts/v2/{id}/deliveries     outbox rows for the alert
    GET  /alerts/v2/rules               list alert rules (any role)
    PUT  /alerts/v2/rules/{id}          edit a rule (admin only)

TEST MODE: every alert created through this API is labelled
TEST unless the caller explicitly passes is_test=false AND the
deployment is live. The SMS/email providers default to test
mode (log only), so no endpoint here can send a real message.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from alerts_engine import (
    InMemoryAlertStore, apply_role_scope, escalate_alert,
    find_unacknowledged_urgent, transition_alert,
)
from sms_provider import InMemoryOutbox, SendingConfig, template_id_for


# ---------------------------------------------------------------------------
# Caller placeholder — coordinator replaces with real auth (see docstring)
# ---------------------------------------------------------------------------

def get_caller(role: str = Query("viewer"),
               district: Optional[str] = Query(None),
               state: Optional[str] = Query(None),
               username: str = Query("anonymous")):
    """PLACEHOLDER caller. Replace with the JWT dependency from
    auth.py before live use. Query params exist only so tests can
    exercise role scope without a token."""
    return {"role": role, "district": district, "state": state,
            "username": username}


def _require_admin(caller):
    if caller.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin only.")


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ActionBody(BaseModel):
    note: str = ""


class RuleUpdate(BaseModel):
    threshold: Optional[float] = None
    min_count: Optional[int] = None
    level: Optional[str] = None
    enabled: Optional[bool] = None


class AlertOut(BaseModel):
    id: int
    district_id: Optional[int] = None
    district_name: str
    state_ut: str
    disease: str
    period_start: str
    period_end: str
    level: str
    status: str
    plain_reason: str
    counts_json: dict = Field(default_factory=dict)
    data_dates: Optional[str] = None
    source: str
    is_test: bool
    hospital_name: Optional[str] = None
    created_at: str
    acknowledged_at: Optional[str] = None
    acknowledged_by: Optional[str] = None
    closed_at: Optional[str] = None


def _serialise(alert):
    a = dict(alert)
    for key in ("period_start", "period_end", "created_at",
                "acknowledged_at", "closed_at"):
        value = a.get(key)
        if value is not None and not isinstance(value, str):
            a[key] = value.isoformat() if hasattr(value, "isoformat") else str(value)
    return AlertOut(**a)


# ---------------------------------------------------------------------------
# Router factory
# ---------------------------------------------------------------------------

def create_alerts_router(store=None, outbox=None, config=None,
                         caller_dep=get_caller, user_store=None,
                         sms_store=None):
    store = store or InMemoryAlertStore()
    outbox = outbox or InMemoryOutbox()
    # Caps / limits come from .env (SMS_DAILY_CAP_RS,
    # SMS_MAX_PER_RECIPIENT_PER_DAY, SMS_PAUSED) — see
    # SendingConfig.from_env(). from_dict is kept for tests.
    config = config or SendingConfig.from_env()
    router = APIRouter(prefix="/alerts/v2", tags=["alerts-v2"])

    @router.get("", response_model=list[AlertOut])
    def list_alerts(state: Optional[str] = None,
                    district: Optional[str] = None,
                    disease: Optional[str] = None,
                    level: Optional[str] = None,
                    status: Optional[str] = None,
                    caller: dict = Depends(caller_dep)):
        filters = {"state_ut": state, "district_name": district,
                   "disease": disease, "level": level, "status": status}
        alerts = store.list_all(filters)
        alerts = apply_role_scope(alerts, caller.get("role"),
                                  district=caller.get("district"),
                                  state=caller.get("state"))
        return [_serialise(a) for a in alerts]

    def _action(alert_id: int, action: str, body: ActionBody, caller: dict):
        alert = store.get(alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail="Alert not found.")
        scoped = apply_role_scope([alert], caller.get("role"),
                                  district=caller.get("district"),
                                  state=caller.get("state"))
        if not scoped:
            raise HTTPException(status_code=403,
                                detail="Alert is outside your district/state scope.")
        try:
            updated = transition_alert(store, alert_id, action,
                                       actor=caller.get("username", "anonymous"),
                                       note=body.note)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return _serialise(updated)

    @router.post("/{alert_id}/acknowledge", response_model=AlertOut)
    def acknowledge(alert_id: int, body: ActionBody = ActionBody(),
                    caller: dict = Depends(caller_dep)):
        return _action(alert_id, "acknowledge", body, caller)

    @router.post("/{alert_id}/investigate", response_model=AlertOut)
    def investigate(alert_id: int, body: ActionBody = ActionBody(),
                    caller: dict = Depends(caller_dep)):
        return _action(alert_id, "investigate", body, caller)

    @router.post("/{alert_id}/close", response_model=AlertOut)
    def close(alert_id: int, body: ActionBody = ActionBody(),
              caller: dict = Depends(caller_dep)):
        return _action(alert_id, "close", body, caller)

    @router.post("/{alert_id}/false-alarm", response_model=AlertOut)
    def false_alarm(alert_id: int, body: ActionBody = ActionBody(),
                    caller: dict = Depends(caller_dep)):
        return _action(alert_id, "false_alarm", body, caller)

    @router.get("/{alert_id}/deliveries")
    def deliveries(alert_id: int, caller: dict = Depends(caller_dep)):
        alert = store.get(alert_id)
        if alert is None:
            raise HTTPException(status_code=404, detail="Alert not found.")
        scoped = apply_role_scope([alert], caller.get("role"),
                                  district=caller.get("district"),
                                  state=caller.get("state"))
        if not scoped:
            raise HTTPException(status_code=403,
                                detail="Alert is outside your district/state scope.")
        return {"alert_id": alert_id,
                "is_test": bool(alert.get("is_test")),
                "deliveries": outbox.list(alert_id=alert_id)}

    @router.get("/rules")
    def list_rules(caller: dict = Depends(caller_dep)):
        return {"rules": store.rules,
                "note": "Thresholds are admin-editable defaults, not measured science. See docs/ALERTS.md."}

    @router.put("/rules/{rule_id}")
    def update_rule(rule_id: int, body: RuleUpdate,
                    caller: dict = Depends(caller_dep)):
        _require_admin(caller)
        for rule in store.rules:
            if rule.get("id") == rule_id:
                patch = body.model_dump(exclude_unset=True)
                if "level" in patch and patch["level"] not in ("Watch", "Warning", "Urgent"):
                    raise HTTPException(status_code=400, detail="level must be Watch, Warning or Urgent.")
                rule.update(patch)
                rule["updated_by"] = caller.get("username")
                rule["updated_at"] = datetime.now(timezone.utc).isoformat()
                return {"rule": rule}
        raise HTTPException(status_code=404, detail="Rule not found.")

    @router.post("/escalation-check")
    def escalation_check(caller: dict = Depends(caller_dep)):
        """Find Urgent alerts unacknowledged past the configured
        window and escalate them. Admin / state officer only.

        Escalation RE-NOTIFIES the alert through the shared
        gate (alert_notify.notify_alert): mail to every
        health-authority user + SMS for Urgent — the same
        channels as the original alert. In test mode (or for a
        TEST alert) the re-notification is test-logged only,
        nothing is sent. Before Dec 2026 this endpoint wrote a
        fake outbox record marked test-logged by hand, even for
        real alerts in live mode — so an escalation never
        actually reached anyone."""
        if caller.get("role") not in ("admin", "state_officer"):
            raise HTTPException(status_code=403, detail="Admin or state officer only.")
        hours = 2
        try:
            # ALERT_ESCALATION_HOURS is the .env name;
            # URGENT_ESCALATION_HOURS is the older alias.
            raw = __import__("os").environ.get("ALERT_ESCALATION_HOURS") \
                or __import__("os").environ.get("URGENT_ESCALATION_HOURS", "2")
            hours = int(raw)
        except ValueError:
            hours = 2
        from alert_notify import notify_alert
        escalated = []
        for alert in find_unacknowledged_urgent(store, escalation_hours=hours):
            notification = notify_alert(
                alert, user_store=user_store, sms_store=sms_store,
                outbox=outbox, config=config)
            sms_records = notification.get("sms") or []
            # Integration fix (25 Dec 2026): the in-memory outbox id is a
            # string ("out-...") but alert_escalations.outbox_id is an
            # INTEGER in Postgres. Pass None unless the id is an int.
            _oid = sms_records[0].get("id") if sms_records else None
            esc = escalate_alert(store, alert,
                                 escalated_to=f"state_officer:{alert.get('state_ut')}",
                                 outbox_id=_oid if isinstance(_oid, int) else None,
                                 reason=f"Urgent unacknowledged for over {hours}h.")
            escalated.append({"alert_id": alert["id"], "escalation_id": esc["id"],
                              "notifications": notification})
        return {"escalated": escalated,
                "test_mode": bool(__import__("os").environ.get("SMS_TEST_MODE", "true") != "false"
                                 and __import__("os").environ.get("SMS_TEST_MODE", "true") != "0")}

    return router


# Default router instance (in-memory store) for simple inclusion:
#   app.include_router(router)
router = create_alerts_router()
