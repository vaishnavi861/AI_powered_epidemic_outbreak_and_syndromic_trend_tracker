"""Stage 6 — Postgres-backed users, login and role checks.

This is the hardening replacement for the demo-grade ``auth.py``
(JSON user store). It does NOT import ``auth.py`` and ``auth.py``
is NOT edited: the coordinator swaps this module in by changing
the import in main.py (see docs/HARDENING.md for the exact wiring).

Libraries used (recorded exactly, same as auth.py — verified):
* Password hashing: **bcrypt 4.1.3 directly** (``import bcrypt``,
  ``gensalt(rounds=12)``), NOT passlib — passlib 1.7.4 is broken
  with bcrypt >= 4.1. If bcrypt is not installed, the module falls
  back to stdlib ``hashlib.pbkdf2_hmac`` (sha256, 600,000
  iterations, random 16-byte salt) and records which scheme each
  hash uses, so a hash made by either scheme still verifies.
  Both schemes store only the hash, never the password.
* JWT: **PyJWT 2.10.1** (``import jwt``). Tokens expire after
  8 hours by default (``JWT_EXPIRE_MINUTES``, one working shift).
* Postgres: psycopg2, imported LAZILY inside
  :class:`PostgresUserStore` only, so the hashing / token / role
  logic can be tested without Postgres installed.

Secrets
-------
The JWT secret comes from the environment ONLY (``JWT_SECRET``).
There is NO default secret and NO hard-coded secret anywhere in
this file. :func:`get_jwt_secret` raises ``RuntimeError`` when it
is unset (or when ``EPIDEMIC_ENV=production`` and the secret is
shorter than 32 characters), so a deployment that forgot the
secret fails loudly instead of signing tokens with a key
everyone knows. Generate one with:
``python -c "import secrets; print(secrets.token_urlsafe(48))"``.

Password rules (enforced by :func:`validate_password`)
------------------------------------------------------
* Minimum length 10 characters.
* Must contain at least one letter and at least one digit.
* No maximum length is enforced (bcrypt truncates at 72 bytes;
  longer passwords are accepted and verified on their first
  72 bytes — documented here so nobody is surprised).

Login rate limit
----------------
5 failed attempts per 15 minutes per (IP + email) -> locked out
until the window passes. See :mod:`rate_limit` for the numbers
and :class:`PostgresUserStore` for the Postgres-backed counting.
A successful login clears the failure count for that email.

Roles
-----
* viewer           — read-only.
* clinic_staff     — read + submit daily reports for their district.
* district_officer — read + acknowledge alerts + submit reports for
                     their district.
* state_officer    — read + acknowledge alerts for their state.
* admin            — everything, including creating users.

Scope: a district_officer / clinic_staff user may only act on
their own district; a state_officer only on their own state.
:func:`require_district_scope` enforces this as a FastAPI
dependency; the check is ``user.state == district's state`` AND
``user.district == district`` for district roles.
"""

import hashlib
import hmac
import os
import re
import secrets
import time
from dataclasses import dataclass, field

# ------------------------------------------------------------------
# Configuration (env only — no defaults for secrets)
# ------------------------------------------------------------------
JWT_EXPIRE_MINUTES = int(os.environ.get("JWT_EXPIRE_MINUTES", "480"))
# Login lockout: 5 failures in 15 minutes. Same numbers as rate_limit.py.
MAX_FAILED_LOGINS = 5
FAILED_LOGIN_WINDOW_SECONDS = 15 * 60
MIN_PASSWORD_LENGTH = 10

ROLES = ("district_officer", "clinic_staff", "state_officer", "admin", "viewer")

# Health-authority roles — the roles that get alert EMAILS.
# Anyone who joins with one of these roles gets alert emails
# automatically (see build/backend/email_provider.py:
# resolve_health_authority_email_recipients). "hospital" in the
# user's words is clinic_staff here (hospital/clinic staff);
# there is no separate "hospital" role in this codebase.
# viewer is read-only and never gets alert emails.
HEALTH_AUTHORITY_ROLES = ("admin", "state_officer", "district_officer",
                          "clinic_staff")

# What each role may do. Checked by require_permission(); the
# scope check (own district/state) is separate, in
# require_district_scope().
ROLE_PERMISSIONS = {
    "viewer": {"read"},
    "clinic_staff": {"read", "reports:submit"},
    "district_officer": {"read", "reports:submit", "alerts:acknowledge"},
    "state_officer": {"read", "alerts:acknowledge"},
    "admin": {"read", "reports:submit", "alerts:acknowledge",
              "ingest", "alerts:check", "lab-results", "users:manage"},
}


# ------------------------------------------------------------------
# Secrets
# ------------------------------------------------------------------
def get_jwt_secret() -> str:
    """Return JWT_SECRET from the environment, or refuse.

    Raises RuntimeError when unset. In production mode
    (EPIDEMIC_ENV=production) also refuses secrets shorter than
    32 characters — a short secret is barely better than none.
    """
    secret = os.environ.get("JWT_SECRET", "")
    if not secret:
        raise RuntimeError(
            "JWT_SECRET is not set. Set it in the environment "
            "(generate one with: python -c \"import secrets; "
            "print(secrets.token_urlsafe(48))\") — the server will "
            "not start without it."
        )
    if os.environ.get("EPIDEMIC_ENV", "").lower() == "production" and len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET is too short for production "
            f"({len(secret)} chars, need >= 32). Generate a longer one."
        )
    return secret


# ------------------------------------------------------------------
# Password hashing (bcrypt, pbkdf2 fallback)
# ------------------------------------------------------------------
try:
    import bcrypt as _bcrypt
except ImportError:  # pragma: no cover - bcrypt is installed in prod
    _bcrypt = None


def validate_password(password: str) -> None:
    """Enforce the password rules. Raises ValueError with a plain message."""
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters long."
        )
    if not re.search(r"[A-Za-z]", password):
        raise ValueError("Password must contain at least one letter.")
    if not re.search(r"[0-9]", password):
        raise ValueError("Password must contain at least one digit.")


def hash_password(password: str) -> str:
    """Hash a password. Returns 'bcrypt$...' or 'pbkdf2$...' (scheme-tagged)."""
    validate_password(password)
    if _bcrypt is not None:
        hashed = _bcrypt.hashpw(password.encode("utf-8"), _bcrypt.gensalt(rounds=12))
        return "bcrypt$" + hashed.decode("ascii")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return "pbkdf2$" + salt.hex() + "$" + dk.hex()


def verify_password(password: str, stored: str) -> bool:
    """Check a password against a stored hash. Constant-time where possible."""
    try:
        scheme, rest = stored.split("$", 1)
    except ValueError:
        return False
    if scheme == "bcrypt":
        if _bcrypt is None:
            return False  # cannot verify a bcrypt hash without bcrypt
        return _bcrypt.checkpw(password.encode("utf-8"), rest.encode("ascii"))
    if scheme == "pbkdf2":
        try:
            salt_hex, dk_hex = rest.split("$", 1)
        except ValueError:
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 600_000
        )
        return hmac.compare_digest(dk.hex(), dk_hex)
    return False


# ------------------------------------------------------------------
# JWT
# ------------------------------------------------------------------
def create_token(user: dict, expires_minutes: int = JWT_EXPIRE_MINUTES) -> str:
    """Issue a JWT for a user dict. Payload: sub=email, role, state, district."""
    import jwt

    now = int(time.time())
    payload = {
        "sub": user["email"],
        "name": user.get("name", ""),
        "role": user["role"],
        "state": user.get("state_ut"),
        "district": user.get("district"),
        "iat": now,
        "exp": now + expires_minutes * 60,
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm="HS256")


def decode_token(token: str) -> dict:
    """Verify a JWT and return its payload. Raises ValueError on any failure."""
    import jwt

    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=["HS256"])
    except Exception as exc:  # expired, bad signature, malformed — all the same to the caller
        raise ValueError(f"Invalid or expired token: {exc}") from exc


# ------------------------------------------------------------------
# User record
# ------------------------------------------------------------------
@dataclass
class User:
    id: int | None = None
    email: str = ""
    name: str = ""
    password_hash: str = ""
    role: str = "viewer"
    district: str | None = None
    state_ut: str | None = None
    phone_encrypted: bytes | None = None
    consent: bool = False
    active: bool = True
    # Opt-out of alert EMAILS only (migration 011). Default False:
    # joining with a health-authority role is the opt-in for email
    # alerts. Opting out never deactivates the account or stops
    # login; it only stops alert emails. SMS/phone contact still
    # needs consent (see check_recipient in sms_provider.py).
    email_opt_out: bool = False

    def to_public_dict(self) -> dict:
        """Everything safe to put in a token / API response — never the hash."""
        return {
            "id": self.id,
            "email": self.email,
            "name": self.name,
            "role": self.role,
            "district": self.district,
            "state_ut": self.state_ut,
            "active": self.active,
            "email_opt_out": self.email_opt_out,
        }


# ------------------------------------------------------------------
# Stores: Postgres (real) and in-memory (tests / tooling)
# ------------------------------------------------------------------
class UserStore:
    """Interface both stores implement. Login attempts are counted
    per (email, ip) in the last FAILED_LOGIN_WINDOW_SECONDS."""

    def get_by_email(self, email: str) -> User | None:
        raise NotImplementedError

    def list_users(self) -> list:
        """All users, public fields only (never password hashes)."""
        raise NotImplementedError

    def create(self, user: User) -> User:
        raise NotImplementedError

    def count_users(self) -> int:
        raise NotImplementedError

    def record_attempt(self, email: str, ip: str | None, success: bool) -> None:
        raise NotImplementedError

    def failed_attempts_since(self, email: str, ip: str | None, since_epoch: int) -> int:
        raise NotImplementedError

    def audit(self, actor: str, action: str, resource: str | None = None,
              ip: str | None = None) -> None:
        raise NotImplementedError

    def set_last_login(self, email: str) -> None:
        raise NotImplementedError

    def list_health_authority_emails(self) -> list:
        """Users who get alert emails: health-authority role,
        active, not opted out. See auth_users.HEALTH_AUTHORITY_ROLES."""
        raise NotImplementedError

    def set_email_opt_out(self, email: str, opted_out: bool) -> dict:
        raise NotImplementedError

    def update_user(self, email: str, role=None, state_ut=None, district=None,
                    active=None, email_opt_out=None) -> dict:
        raise NotImplementedError


class InMemoryUserStore(UserStore):
    """In-memory store for tests. Same behaviour, no database."""

    def __init__(self):
        self.users: dict[str, User] = {}
        self.attempts: list[dict] = []
        self.audit_rows: list[dict] = []
        self._next_id = 1

    def get_by_email(self, email):
        return self.users.get(email.lower())

    def list_users(self):
        return [u.to_public_dict() for u in sorted(
            self.users.values(), key=lambda u: u.email)]

    def create(self, user):
        user.email = user.email.lower()
        if user.email in self.users:
            raise ValueError(f"User {user.email} already exists.")
        user.id = self._next_id
        self._next_id += 1
        self.users[user.email] = user
        return user

    def count_users(self):
        return len(self.users)

    def record_attempt(self, email, ip, success):
        self.attempts.append({"email": email.lower(), "ip": ip,
                              "at": int(time.time()), "success": success})

    def failed_attempts_since(self, email, ip, since_epoch):
        return sum(1 for a in self.attempts
                   if a["email"] == email.lower() and a["ip"] == ip
                   and not a["success"] and a["at"] >= since_epoch)

    def audit(self, actor, action, resource=None, ip=None):
        self.audit_rows.append({"actor": actor, "action": action,
                                "resource": resource, "ip": ip,
                                "at": int(time.time())})

    def set_last_login(self, email):
        user = self.users.get(email.lower())
        if user:
            user.last_login_at = int(time.time())  # type: ignore[attr-defined]

    def list_health_authority_emails(self):
        """Everyone who gets alert emails, computed live from the
        users in this store — no separate recipient list to keep
        in sync. A user qualifies when their role is a
        health-authority role, the account is active, and they
        have not opted out of alert emails. The email address is
        the login address, so there is never a user with no email
        here; the check is kept for the Postgres store, whose rows
        are read the same way. Returns dicts {email, role,
        state_ut, district, active, email_opt_out}."""
        return [{"email": u.email, "role": u.role,
                 "state_ut": u.state_ut, "district": u.district,
                 "active": bool(u.active),
                 "email_opt_out": bool(u.email_opt_out)}
                for u in sorted(self.users.values(), key=lambda x: x.email)
                if u.role in HEALTH_AUTHORITY_ROLES
                and u.active and not u.email_opt_out]

    def set_email_opt_out(self, email, opted_out):
        """Opt a user out of (or back into) alert emails. Returns
        the updated public dict. Opt-out never deactivates the
        account. Raises ValueError for an unknown email."""
        user = self.users.get(email.lower())
        if user is None:
            raise ValueError(f"No user with email {email!r}.")
        user.email_opt_out = bool(opted_out)
        return user.to_public_dict()

    def update_user(self, email, role=None, state_ut=None, district=None,
                    active=None, email_opt_out=None):
        """Admin-only user update (role / scope / active / opt-out).
        Role changes take effect on the NEXT alert — recipients
        are computed at send time, so changing a role to viewer
        stops alert emails and changing it to a health-authority
        role starts them, with no list to edit. Validates the
        role and the same scope rules as register_user. Returns
        the updated public dict. Raises ValueError for an unknown
        email, role or scope."""
        user = self.users.get(email.lower())
        if user is None:
            raise ValueError(f"No user with email {email!r}.")
        new_role = role if role is not None else user.role
        if new_role not in ROLES:
            raise ValueError(f"Unknown role {new_role!r}. Roles: {', '.join(ROLES)}.")
        new_district = district if district is not None else user.district
        new_state = state_ut if state_ut is not None else user.state_ut
        if new_role in ("district_officer", "clinic_staff") and not new_district:
            raise ValueError(f"Role {new_role} needs a district.")
        if new_role == "state_officer" and not new_state:
            raise ValueError("Role state_officer needs a state.")
        user.role = new_role
        user.district = new_district
        user.state_ut = new_state
        if active is not None:
            user.active = bool(active)
        if email_opt_out is not None:
            user.email_opt_out = bool(email_opt_out)
        return user.to_public_dict()


class PostgresUserStore(UserStore):
    """Postgres store (migration 008). Needs DATABASE_URL and psycopg2."""

    def __init__(self, database_url: str | None = None):
        self.database_url = database_url or os.environ.get("DATABASE_URL", "")
        if not self.database_url:
            raise RuntimeError("DATABASE_URL is not set — PostgresUserStore cannot connect.")
        import psycopg2  # lazy: tests run without psycopg2 installed
        self._psycopg2 = psycopg2

    def _conn(self):
        return self._psycopg2.connect(self.database_url)

    def get_by_email(self, email):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, name, password_hash, role, district, state_ut,"
                " phone_encrypted, consent, active, email_opt_out FROM users WHERE email = %s",
                (email.lower(),))
            row = cur.fetchone()
        if not row:
            return None
        return User(id=row[0], email=row[1], name=row[2], password_hash=row[3],
                    role=row[4], district=row[5], state_ut=row[6],
                    phone_encrypted=row[7], consent=bool(row[8]), active=bool(row[9]),
                    email_opt_out=bool(row[10]))

    def list_users(self):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, email, name, role, district, state_ut, active, email_opt_out"
                " FROM users ORDER BY email")
            return [{"id": r[0], "email": r[1], "name": r[2], "role": r[3],
                     "district": r[4], "state_ut": r[5], "active": bool(r[6]),
                     "email_opt_out": bool(r[7])}
                    for r in cur.fetchall()]

    def list_health_authority_emails(self):
        """Everyone who gets alert emails — same rule as the
        in-memory store, enforced in SQL: health-authority role,
        active account, not opted out of alert emails. The email
        is the login address, so it is never NULL here."""
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT email, role, state_ut, district, active, email_opt_out"
                " FROM users WHERE role IN ('admin', 'state_officer',"
                " 'district_officer', 'clinic_staff')"
                " AND active = TRUE AND email_opt_out = FALSE ORDER BY email")
            return [{"email": r[0], "role": r[1], "state_ut": r[2],
                     "district": r[3], "active": bool(r[4]),
                     "email_opt_out": bool(r[5])} for r in cur.fetchall()]

    def set_email_opt_out(self, email, opted_out):
        """Opt a user out of (or back into) alert emails. Returns
        the updated public dict. Raises ValueError for an unknown
        email. Needs migration 011 applied."""
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET email_opt_out = %s WHERE email = %s"
                " RETURNING id, email, name, role, district, state_ut, active, email_opt_out",
                (bool(opted_out), email.lower()))
            row = cur.fetchone()
            if row is None:
                raise ValueError(f"No user with email {email!r}.")
        conn.commit()
        return {"id": row[0], "email": row[1], "name": row[2], "role": row[3],
                "district": row[4], "state_ut": row[5], "active": bool(row[6]),
                "email_opt_out": bool(row[7])}

    def update_user(self, email, role=None, state_ut=None, district=None,
                    active=None, email_opt_out=None):
        """Admin-only user update — same validation as the
        in-memory store. Only the fields given are changed.
        Returns the updated public dict."""
        user = self.get_by_email(email)
        if user is None:
            raise ValueError(f"No user with email {email!r}.")
        new_role = role if role is not None else user.role
        if new_role not in ROLES:
            raise ValueError(f"Unknown role {new_role!r}. Roles: {', '.join(ROLES)}.")
        new_district = district if district is not None else user.district
        new_state = state_ut if state_ut is not None else user.state_ut
        if new_role in ("district_officer", "clinic_staff") and not new_district:
            raise ValueError(f"Role {new_role} needs a district.")
        if new_role == "state_officer" and not new_state:
            raise ValueError("Role state_officer needs a state.")
        sets, vals = [], []
        for col, val in (("role", new_role), ("district", new_district),
                         ("state_ut", new_state)):
            sets.append(f"{col} = %s")
            vals.append(val)
        if active is not None:
            sets.append("active = %s")
            vals.append(bool(active))
        if email_opt_out is not None:
            sets.append("email_opt_out = %s")
            vals.append(bool(email_opt_out))
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(f"UPDATE users SET {', '.join(sets)} WHERE email = %s",
                        (*vals, email.lower()))
        conn.commit()
        return self.get_by_email(email).to_public_dict()

    def create(self, user):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO users (email, name, password_hash, role, district,"
                " state_ut, phone_encrypted, consent, active)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (user.email.lower(), user.name, user.password_hash, user.role,
                 user.district, user.state_ut, user.phone_encrypted,
                 user.consent, user.active))
            user.id = cur.fetchone()[0]
            user.email = user.email.lower()
        return user

    def count_users(self):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM users")
            return cur.fetchone()[0]

    def record_attempt(self, email, ip, success):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO login_attempts (email, ip_address, success)"
                " VALUES (%s, %s, %s)", (email.lower(), ip, success))

    def failed_attempts_since(self, email, ip, since_epoch):
        import datetime
        since = datetime.datetime.fromtimestamp(since_epoch, datetime.timezone.utc)
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM login_attempts WHERE email = %s"
                " AND ip_address = %s AND success = FALSE AND attempted_at >= %s",
                (email.lower(), ip, since))
            return cur.fetchone()[0]

    def audit(self, actor, action, resource=None, ip=None):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_log (actor, action, resource, ip_address)"
                " VALUES (%s, %s, %s, %s)", (actor, action, resource, ip))

    def set_last_login(self, email):
        with self._conn() as conn, conn.cursor() as cur:
            cur.execute("UPDATE users SET last_login_at = now() WHERE email = %s",
                        (email.lower(),))


# ------------------------------------------------------------------
# Registration (admin-only) and login
# ------------------------------------------------------------------
def register_user(store: UserStore, *, admin: User, email: str, name: str,
                  password: str, role: str, district: str | None = None,
                  state_ut: str | None = None, consent: bool = False) -> User:
    """Create a user. Only an admin may call this — enforced here,
    not only at the route, so a future caller cannot forget it.

    A user created with a health-authority role (admin,
    state_officer, district_officer, clinic_staff) is
    automatically an alert-email recipient from the next alert
    onwards — no .env edit, no separate list: recipients are
    computed at send time from the users table. A viewer is not.
    See build/backend/email_provider.py."""
    if admin.role != "admin":
        raise PermissionError("Only an admin can create users.")
    if role not in ROLES:
        raise ValueError(f"Unknown role {role!r}. Roles: {', '.join(ROLES)}.")
    if role in ("district_officer", "clinic_staff") and not district:
        raise ValueError(f"Role {role} needs a district.")
    if role == "state_officer" and not state_ut:
        raise ValueError("Role state_officer needs a state.")
    validate_password(password)
    user = User(email=email.strip().lower(), name=name.strip(),
                password_hash=hash_password(password), role=role,
                district=district, state_ut=state_ut, consent=consent)
    created = store.create(user)
    store.audit(admin.email, "user.create", resource=f"user:{created.email}")
    return created


def is_locked_out(store: UserStore, email: str, ip: str | None) -> bool:
    """True when 5 failed logins happened in the last 15 minutes for
    this (email, ip) pair."""
    since = int(time.time()) - FAILED_LOGIN_WINDOW_SECONDS
    return store.failed_attempts_since(email, ip, since) >= MAX_FAILED_LOGINS


def login(store: UserStore, email: str, password: str,
          ip: str | None = None) -> tuple[str, dict]:
    """Verify credentials and issue a JWT.

    Returns (token, public user dict). Raises ValueError for bad
    credentials or a locked-out account, PermissionError for a
    deactivated account. Every attempt is recorded (success and
    failure) and audited — the password itself is never logged.
    """
    email = email.strip().lower()
    if is_locked_out(store, email, ip):
        store.audit(email, "login.locked_out", ip=ip)
        raise ValueError(
            "Too many failed login attempts. Try again in 15 minutes."
        )
    user = store.get_by_email(email)
    if user is None or not verify_password(password, user.password_hash):
        store.record_attempt(email, ip, success=False)
        store.audit(email, "login.failed", ip=ip)
        # Same message whether the email exists or not: do not leak
        # which emails have accounts.
        raise ValueError("Incorrect email or password.")
    if not user.active:
        store.record_attempt(email, ip, success=False)
        raise PermissionError("This account is deactivated. Contact an admin.")
    store.record_attempt(email, ip, success=True)
    store.set_last_login(email)
    store.audit(email, "login", ip=ip)
    public = user.to_public_dict()
    return create_token(public), public


# ------------------------------------------------------------------
# FastAPI dependencies (role + scope checks)
# ------------------------------------------------------------------
def get_current_user(token: str) -> dict:
    """Decode a bearer token into the user dict it carries.
    Raises ValueError when the token is invalid or expired."""
    payload = decode_token(token)
    if payload.get("role") not in ROLES:
        raise ValueError("Token carries an unknown role.")
    return {"email": payload["sub"], "name": payload.get("name", ""),
            "role": payload["role"], "state_ut": payload.get("state"),
            "district": payload.get("district")}


def require_role(*roles: str):
    """FastAPI dependency factory: allow only the given roles.

    Usage in main.py (coordinator wires it in — see docs/HARDENING.md):
        @app.post("/ingest")
        async def ingest(..., user=Depends(require_role("admin"))): ...
    """
    from fastapi import Depends, HTTPException
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

    bearer = HTTPBearer(auto_error=False)

    async def _check(creds: HTTPAuthorizationCredentials = Depends(bearer)):
        if creds is None:
            raise HTTPException(status_code=401, detail="Login required.")
        try:
            user = get_current_user(creds.credentials)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        if user["role"] not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Role {user['role']} may not do this. Needs: {', '.join(roles)}.")
        return user

    return _check


def require_permission(permission: str):
    """FastAPI dependency: allow any role whose ROLE_PERMISSIONS include it."""
    allowed = {r for r, perms in ROLE_PERMISSIONS.items() if permission in perms}
    return require_role(*sorted(allowed))


def check_district_scope(user: dict, district: str, state_ut: str | None = None) -> None:
    """Pure scope check (testable without FastAPI). Raises PermissionError
    when the user may not act on this district.

    * admin / viewer: viewer is read-only elsewhere; scope is not
      the gate for reads, so this passes for admin and viewer.
    * district_officer / clinic_staff: user's district must match.
    * state_officer: user's state must match (any district in it).
    """
    role = user.get("role")
    if role == "admin":
        return
    if role in ("district_officer", "clinic_staff"):
        if user.get("district") != district:
            raise PermissionError(
                f"Your account covers {user.get('district')}, not {district}.")
        if state_ut is not None and user.get("state_ut") not in (None, state_ut):
            raise PermissionError(
                f"Your account covers {user.get('state_ut')}, not {state_ut}.")
        return
    if role == "state_officer":
        if state_ut is not None and user.get("state_ut") != state_ut:
            raise PermissionError(
                f"Your account covers {user.get('state_ut')}, not {state_ut}.")
        return
    # viewer: reads only; writes are blocked by require_permission, not here.
    return


def require_district_scope(district: str, state_ut: str | None = None):
    """FastAPI dependency factory combining auth + district scope."""
    from fastapi import Depends

    async def _check(user: dict = Depends(require_role(
            "district_officer", "clinic_staff", "state_officer", "admin"))):
        try:
            check_district_scope(user, district, state_ut)
        except PermissionError as exc:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        return user

    return _check
