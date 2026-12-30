"""Login + roles for the epidemic tracker — Limit 4 fix.

Standalone module: it does NOT import main.py, and main.py was NOT
edited for this. The integrator wires it in with one call::

    from auth import register_auth_routes
    register_auth_routes(app)          # adds /auth/login, /auth/register, /auth/me

and then protects the write endpoints, e.g.::

    from fastapi import Depends
    from auth import require_permission, require_role

    @app.post("/ingest")
    async def ingest(..., user=Depends(require_permission("ingest"))):
        ...

    @app.post("/alerts/check")
    def check_alert(..., user=Depends(require_permission("alerts:check"))):
        ...

Roles and permissions
---------------------
* viewer          — read-only (GET endpoints). Cannot acknowledge
                    alerts, ingest, check alerts, or write lab results.
* district_officer — read + acknowledge alerts for their own district.
* state_officer   — read + acknowledge alerts for their own state.
* hospital_admin  — read + acknowledge alerts for their own hospital
                    / district (bed-capacity view).
* admin           — everything: all writes including /ingest,
                    /alerts/check, /lab-results, and managing users.

"Own district/state" is enforced by the scope fields on the user
(``state`` / ``district``); the endpoint checks
``user["state"] == alert["state"]`` (and district likewise) before
acknowledging. That scope check lives in the endpoint, not here —
this module only says which permission a role has. The permission
table is :data:`ROLE_PERMISSIONS`.

Libraries used (recorded exactly — see AUTH-SETUP.md)
------------------------------------------------------
* JWT: **PyJWT 2.10.1** (``import jwt``). python-jose was NOT used:
  it is unmaintained and was not installed; PyJWT is the maintained
  equivalent and was verified in the sandbox venv.
* Password hashing: **bcrypt 4.1.3 directly** (``import bcrypt``,
  ``gensalt(rounds=12)``), NOT passlib — passlib 1.7.4 is broken
  with bcrypt >= 4.1 (it reads ``bcrypt.__about__`` which no longer
  exists). If bcrypt is not installed, the module falls back to
  stdlib ``hashlib.pbkdf2_hmac`` (sha256, 600,000 iterations, random
  16-byte salt) and records which scheme each hash uses, so a hash
  made by either scheme still verifies. Both schemes store only
  the hash, never the password.
* FastAPI is imported lazily inside :func:`register_auth_routes`,
  so the core functions (hash / verify / token) can be tested
  without FastAPI installed.

Secrets
-------
The JWT secret comes from the environment / ``.env`` only
(``JWT_SECRET``). There is NO default secret and NO hard-coded
secret anywhere in this file: :func:`get_jwt_secret` raises
``RuntimeError`` when it is unset, so a deployment that forgot
the secret fails loudly instead of signing tokens with a key
everyone knows. Tokens expire after 8 hours by default
(``JWT_EXPIRE_MINUTES``, one working shift).

Users store
-----------
Users live in a JSON file (default ``build/backend/users.json``)
managed by :class:`UserStore`: ``{username: {password_hash,
role, state, district, ...}}``. Passwords are hashed at creation
time — the file NEVER contains a plaintext password. Accounts are
created by an admin via ``POST /auth/register`` (the first admin
is created by hand — see AUTH-SETUP.md). There are NO demo
accounts and NO demo passwords anywhere in this project. The JSON
store is a deliberate stand-in for the Day 3 Postgres ``users``
table — the integrator moves it to Postgres before any real
deployment (see "not production-grade" in AUTH-SETUP.md).
"""

import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Small .env loader (stdlib only — same approach as sms.py; each module
# stays standalone so it can be tested on its own).
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_HERE, ".env")
_DEFAULT_USERS_PATH = os.path.join(_HERE, "users.json")


def _load_dotenv(path=_ENV_PATH):
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key, value = key.strip(), value.strip().strip("'\"")
                # Expand ${OTHER_VAR} from values already in the
                # environment (e.g. DATABASE_URL built from
                # POSTGRES_PASSWORD, listed above it in .env).
                while "${" in value:
                    start = value.find("${")
                    end = value.find("}", start)
                    if end == -1:
                        break
                    var = value[start + 2:end]
                    value = value[:start] + os.environ.get(var, "") + value[end + 1:]
                if key and key not in os.environ:
                    os.environ[key] = value
    except FileNotFoundError:
        pass


_load_dotenv()

# ---------------------------------------------------------------------------
# Roles and permissions
# ---------------------------------------------------------------------------

ROLES = ("admin", "state_officer", "district_officer", "hospital_admin", "viewer")

# Permission names are the strings endpoints check with
# require_permission(...). "read" is implicit for every role (all
# GET endpoints stay open to any logged-in user).
ROLE_PERMISSIONS = {
    "viewer": set(),
    "district_officer": {"alerts:acknowledge"},
    # state_officer also submits lab results (a District Surveillance
    # Officer / state officer files them on a lab's behalf — see
    # docs/LAB-LINK.md). Added by the integrator, 25 Dec 2026.
    "state_officer": {"alerts:acknowledge", "lab-results:write"},
    "hospital_admin": {"alerts:acknowledge"},
    "admin": {
        "alerts:acknowledge",
        "ingest",
        "alerts:check",
        "lab-results:write",
        "users:manage",
    },
}

# Which permission each existing write endpoint needs (for the
# integrator — these are NOT enforced until main.py is wired):
#   POST /ingest            -> "ingest"            (admin only)
#   POST /alerts/check      -> "alerts:check"      (admin only)
#   POST /lab-results       -> "lab-results:write" (admin only)
#   POST /alerts/{id}/ack   -> "alerts:acknowledge" (officers + admin,
#                              scoped to their own state/district)
#   POST /auth/register     -> "users:manage"      (admin only)


def has_permission(role, permission):
    """True when ``role`` is allowed ``permission``."""
    return permission in ROLE_PERMISSIONS.get(role, set())


def can_acknowledge_alert(user, alert):
    """Scope check for alert acknowledgement.

    ``user`` is the decoded token payload (``sub``, ``role``,
    ``state``, ``district``); ``alert`` is an alert dict with
    ``state`` / ``district``. Admin can acknowledge any alert.
    Officers can only acknowledge alerts in their own state (and,
    for district officers, their own district). Viewers cannot
    acknowledge at all.
    """
    role = user.get("role")
    if role == "admin":
        return True
    if not has_permission(role, "alerts:acknowledge"):
        return False
    if user.get("state") and alert.get("state") != user["state"]:
        return False
    if role == "district_officer" and user.get("district"):
        if alert.get("district") and alert["district"] != user["district"]:
            return False
    return True


# ---------------------------------------------------------------------------
# Password hashing — bcrypt if installed, else stdlib pbkdf2.
# ---------------------------------------------------------------------------

try:
    import bcrypt as _bcrypt

    _HASH_SCHEME = "bcrypt"
except ImportError:  # pragma: no cover - exercised only without bcrypt
    _bcrypt = None
    _HASH_SCHEME = "pbkdf2"


def hash_password(password):
    """Hash a password. Returns a string starting with ``$2b$`` (bcrypt)
    or ``pbkdf2$`` (fallback) so :func:`verify_password` knows the scheme.
    """
    if not isinstance(password, str) or len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if _bcrypt is not None:
        hashed = _bcrypt.hashpw(password.encode("utf-8"), _bcrypt.gensalt(rounds=12))
        return hashed.decode("utf-8")
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 600_000)
    return f"pbkdf2$600000${salt.hex()}${dk.hex()}"


def verify_password(password, password_hash):
    """Check a password against a stored hash (either scheme).
    Uses constant-time comparison for the pbkdf2 path; bcrypt's
    own checkpw is already constant-time."""
    if not password_hash:
        return False
    if password_hash.startswith("$2b$"):
        if _bcrypt is None:
            return False  # bcrypt hash, but bcrypt is not installed here
        try:
            return _bcrypt.checkpw(password.encode("utf-8"),
                                   password_hash.encode("utf-8"))
        except ValueError:
            return False
    if password_hash.startswith("pbkdf2$"):
        try:
            _, iters, salt_hex, dk_hex = password_hash.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iters))
            return hmac.compare_digest(dk.hex(), dk_hex)
        except (ValueError, TypeError):
            return False
    return False


# ---------------------------------------------------------------------------
# JWT — PyJWT
# ---------------------------------------------------------------------------

ALGORITHM = "HS256"
DEFAULT_EXPIRE_MINUTES = 8 * 60  # one working shift


def get_jwt_secret():
    """JWT secret from the environment only. No default, no fallback.

    Raises RuntimeError when JWT_SECRET is unset — a deployment
    that forgot it must fail loudly, not sign tokens with a
    guessable key. For local runs, set it in .env (see
    .env.example) or export JWT_SECRET before starting uvicorn.
    """
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        raise RuntimeError(
            "JWT_SECRET is not set. Put it in build/backend/.env "
            "(see .env.example) or export JWT_SECRET — there is no "
            "default secret. Tokens cannot be issued without one."
        )
    if len(secret) < 32:
        raise RuntimeError(
            "JWT_SECRET is too short (under 32 characters). Use a long "
            "random string — e.g. `python -c \"import secrets; "
            "print(secrets.token_hex(32))\"`."
        )
    return secret


def create_access_token(username, role, state=None, district=None,
                        expires_minutes=None):
    """Issue a JWT. Payload: sub (username), role, state, district,
    iat, exp. Returns the token string."""
    import jwt

    minutes = (DEFAULT_EXPIRE_MINUTES if expires_minutes is None
               else expires_minutes)
    now = datetime.now(timezone.utc)
    payload = {
        "sub": username,
        "role": role,
        "state": state,
        "district": district,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=ALGORITHM)


def decode_access_token(token):
    """Verify a JWT and return its payload dict. Raises ValueError
    with a plain message on any failure (expired, bad signature,
    wrong shape) — the route turns that into HTTP 401."""
    import jwt

    try:
        payload = jwt.decode(token, get_jwt_secret(),
                             algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise ValueError("Token has expired — log in again.")
    except jwt.InvalidTokenError as exc:
        raise ValueError(f"Invalid token: {exc}")
    if payload.get("role") not in ROLES:
        raise ValueError(f"Unknown role in token: {payload.get('role')!r}.")
    return payload


def authenticate_user(store, username, password):
    """Check username/password against a UserStore. Returns the user
    dict on success, None on failure (wrong user OR wrong password
    — the caller must not say which, to avoid user enumeration)."""
    user = store.get_user(username)
    if user is None:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return user


# ---------------------------------------------------------------------------
# Users store (JSON file of hashed passwords — see module docstring)
# ---------------------------------------------------------------------------

class UserStore:
    """JSON users file: {username: {password_hash, role, state,
    district, full_name}}. Accounts are created by an admin via
    POST /auth/register (see AUTH-SETUP.md for the first-admin
    bootstrap). The file must be git-ignored (it is — see
    .gitignore) and must never contain a plaintext password."""

    def __init__(self, path=_DEFAULT_USERS_PATH):
        self.path = path
        self.users = {}
        self.load()

    def load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self.users = data
        except (FileNotFoundError, json.JSONDecodeError):
            self.users = {}

    def save(self):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(self.users, fh, indent=2, ensure_ascii=False)

    def get_user(self, username):
        # Reload from disk first: another process (scripts/e2e_test.py,
        # scripts/create_admin.py, a second uvicorn worker) may have
        # added a user since this store was created. Without this,
        # a user created after the server started can never log in
        # until restart (found by the native e2e run, 25 Dec 2026:
        # legacy login 401'd for exactly this reason). The file is
        # tiny and this path is login-only, so the re-read is cheap.
        self.load()
        user = self.users.get(username)
        if user is None:
            return None
        return {"username": username, **user}

    def public_user(self, username):
        """User dict WITHOUT the password hash (safe to return from /auth/me)."""
        user = self.get_user(username)
        if user is None:
            return None
        user.pop("password_hash", None)
        return user

    def add_user(self, username, password, role, state=None, district=None,
                 full_name=None):
        # Reload first for the same reason as get_user: do not clobber
        # a user another process added since this store was created.
        self.load()
        if username in self.users:
            raise ValueError(f"User {username!r} already exists.")
        if role not in ROLES:
            raise ValueError(f"Unknown role {role!r}. Roles: {', '.join(ROLES)}.")
        self.users[username] = {
            "password_hash": hash_password(password),
            "role": role,
            "state": state,
            "district": district,
            "full_name": full_name,
        }
        self.save()
        return self.public_user(username)


_ACTIVE_STORE = None  # set by register_auth_routes(app, store)


def get_user_store(path=None):
    """The store the routes and dependencies share. ``register_auth_routes``
    sets it; before that (or in standalone use) it is a fresh
    default-path store. This sharing matters: ``require_permission``
    must check the SAME users file ``/auth/login`` authenticated
    against, or every protected call would 401."""
    global _ACTIVE_STORE
    if path is not None:
        return UserStore(path)
    if _ACTIVE_STORE is None:
        _ACTIVE_STORE = UserStore()
    return _ACTIVE_STORE


# ---------------------------------------------------------------------------
# FastAPI routes + dependencies (lazy import — core works without FastAPI)
# ---------------------------------------------------------------------------

def _postgres_public_user(email):
    """Fallback lookup in the Postgres users table (auth_users.py).

    Accounts created by scripts/create_admin.py live in Postgres,
    not in users.json — but the legacy-guarded write endpoints
    (POST /ingest, /alerts/check, /lab-results) authenticate
    through this module. Without this fallback a real Postgres
    admin could log in (via /auth/v2/login) yet get 401 "User no
    longer exists" on every write. Returns the legacy-shaped
    public user dict, or None when there is no such account (or
    no DATABASE_URL to check). Never raises: a failed lookup is
    the same as "no such user" to the caller.
    """
    try:
        from auth_users import PostgresUserStore
        user = PostgresUserStore().get_by_email(email)
    except Exception:
        return None
    if user is None:
        return None
    return {"username": user.email, "role": user.role,
            "state": user.state_ut, "district": user.district,
            "full_name": user.name}


def _get_current_user(store=None):
    """Build the FastAPI dependency that reads the Bearer token.

    The store is resolved PER REQUEST (via get_user_store()), not
    captured at decoration time — endpoints are decorated at import,
    before register_auth_routes() runs, so capturing the store early
    would pin the wrong (default-path) file."""

    from fastapi import Depends, HTTPException
    from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

    bearer = HTTPBearer(auto_error=False)

    def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
        if credentials is None:
            raise HTTPException(status_code=401,
                                detail="Not logged in — send a Bearer token.")
        try:
            payload = decode_access_token(credentials.credentials)
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
        user = (store or get_user_store()).public_user(payload["sub"])
        if user is None:
            # Postgres admin (scripts/create_admin.py) — see
            # _postgres_public_user above.
            user = _postgres_public_user(payload["sub"])
        if user is None:
            raise HTTPException(status_code=401,
                                detail="User no longer exists — log in again.")
        return user

    return get_current_user


def require_role(*roles):
    """FastAPI dependency: allow only these roles (HTTP 403 otherwise).

    Usage: ``user=Depends(require_role("admin"))``. Unknown roles in
    the decorator are a programmer error and raise at import time.
    """
    from fastapi import Depends, HTTPException

    bad = [r for r in roles if r not in ROLES]
    if bad:
        raise ValueError(f"Unknown role(s) in require_role: {bad}.")

    def check(user=Depends(_get_current_user())):
        if user["role"] not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Role {user['role']!r} cannot do this — "
                       f"needs one of: {', '.join(roles)}.")
        return user

    return check


def require_permission(permission):
    """FastAPI dependency: allow only roles that have ``permission``
    (see ROLE_PERMISSIONS). Usage: ``Depends(require_permission("ingest"))``.
    """
    from fastapi import Depends, HTTPException

    def check(user=Depends(_get_current_user())):
        if not has_permission(user["role"], permission):
            raise HTTPException(
                status_code=403,
                detail=f"Role {user['role']!r} does not have permission "
                       f"{permission!r}.")
        return user

    return check


def register_auth_routes(app, store=None):
    """Attach the auth endpoints to a FastAPI app. The integrator
    calls this once in main.py — nothing else in main.py changes
    except adding the Depends(...) guards on the write endpoints.

    * POST /auth/login    {username, password} -> {access_token,
      token_type: "bearer", role, username}. 401 on bad credentials.
    * POST /auth/register {username, password, role, state?,
      district?, full_name?} -> the new user (no password hash).
      Admin only (requires permission "users:manage"). This is how
      a real admin creates officers; there is NO public self-signup.
    * GET  /auth/me       -> the logged-in user's public record.
    """
    from fastapi import Depends, HTTPException
    from pydantic import BaseModel

    global _ACTIVE_STORE
    store = store or get_user_store()
    _ACTIVE_STORE = store  # dependencies (require_permission etc.)
    # must share this exact store — see get_user_store().
    get_current_user = _get_current_user(store)

    class LoginRequest(BaseModel):
        username: str
        password: str

    class RegisterRequest(BaseModel):
        username: str
        password: str
        role: str
        state: str | None = None
        district: str | None = None
        full_name: str | None = None

    @app.post("/auth/login")
    def login(body: LoginRequest):
        user = authenticate_user(store, body.username, body.password)
        if user is None:
            raise HTTPException(status_code=401,
                                detail="Wrong username or password.")
        token = create_access_token(user["username"], user["role"],
                                    state=user.get("state"),
                                    district=user.get("district"))
        return {"access_token": token, "token_type": "bearer",
                "username": user["username"], "role": user["role"]}

    @app.post("/auth/register")
    def register(body: RegisterRequest,
                 admin=Depends(require_permission("users:manage"))):
        try:
            created = store.add_user(body.username, body.password, body.role,
                                     state=body.state, district=body.district,
                                     full_name=body.full_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        return created

    @app.get("/auth/me")
    def me(user=Depends(get_current_user)):
        return user

    return app


# ---------------------------------------------------------------------------
# Standalone test (no server needed — exercises hash/verify/token/roles)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import tempfile

    print("hash scheme:", _HASH_SCHEME)
    # Test-only secret, generated fresh every run and never written
    # anywhere. There is NO default or hard-coded JWT secret: the
    # server still refuses to start without JWT_SECRET in the
    # environment.
    os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
    with tempfile.TemporaryDirectory() as tmp:
        store = UserStore(os.path.join(tmp, "users.json"))
        # Smoke-test accounts, in a throwaway temp file only. The
        # passwords are random per run and never printed — there
        # are no demo logins in this project.
        viewer_pw = secrets.token_urlsafe(16)
        admin_pw = secrets.token_urlsafe(16)
        store.add_user("smoke-viewer", viewer_pw, "viewer")
        store.add_user("smoke-admin", admin_pw, "admin",
                       state="Maharashtra")
        stored = store.get_user("smoke-viewer")
        print("stored hash prefix:", stored["password_hash"][:4],
              "(plaintext password is NOT in the file)")
        print("verify right password:", verify_password(viewer_pw,
                                                        stored["password_hash"]))
        print("verify wrong password:", verify_password("nope-nope-nope",
                                                        stored["password_hash"]))
        token = create_access_token("smoke-viewer", "viewer")
        print("token (first 40 chars):", token[:40] + "...")
        print("decoded payload:",
              {k: v for k, v in decode_access_token(token).items()
               if k not in ("iat", "exp")})
        print("viewer has 'ingest' permission:",
              has_permission("viewer", "ingest"), "-> write DENIED")
        print("admin has 'ingest' permission:",
              has_permission("admin", "ingest"), "-> write ALLOWED")
        print("viewer can acknowledge alert:",
              has_permission("viewer", "alerts:acknowledge"))
        print("district officer can acknowledge own-state alert:",
              can_acknowledge_alert(
                  {"role": "district_officer", "state": "Maharashtra",
                   "district": "Pune"},
                  {"state": "Maharashtra", "district": "Pune"}))
        print("district officer can acknowledge other-state alert:",
              can_acknowledge_alert(
                  {"role": "district_officer", "state": "Maharashtra",
                   "district": "Pune"},
                  {"state": "Telangana", "district": "Hyderabad"}))
