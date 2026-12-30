#!/usr/bin/env python3
"""Stage 6 — Create the FIRST admin user.

Usage:
    python scripts/create_admin.py
    python scripts/create_admin.py --email admin@example.in --name "Admin Name"

The password is ALWAYS prompted interactively (getpass) — it is
never taken from an argument, an environment variable, or code.
This script only works when the users table is EMPTY: it refuses
to run if any user already exists, so it cannot be used to
sneak in a second admin later. Later admins are created by an
existing admin through the API (POST /auth/register, admin-only).

Needs DATABASE_URL in the environment (or .env in the repo root).
Run migrations first:  python db/migrate.py
"""

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "build" / "backend"))

from auth_users import (  # noqa: E402
    PostgresUserStore,
    User,
    hash_password,
    validate_password,
)


def load_dotenv(repo_root: Path) -> None:
    env_file = repo_root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip('"').strip("'")
            # Expand ${OTHER_VAR} from values already in the
            # environment (e.g. DATABASE_URL built from
            # POSTGRES_PASSWORD, listed above it in .env) — the
            # same expansion build/backend/sms.py and auth.py do.
            # Without this, DATABASE_URL keeps the literal template
            # and auth fails.
            while "${" in value:
                start = value.find("${")
                end = value.find("}", start)
                if end == -1:
                    break
                var = value[start + 2:end]
                value = value[:start] + os.environ.get(var, "") + value[end + 1:]
            os.environ.setdefault(key, value)


def main() -> int:
    ap = argparse.ArgumentParser(description="Create the FIRST admin user (users table must be empty).")
    ap.add_argument("--email", required=True, help="Admin email (login name)")
    ap.add_argument("--name", required=True, help="Admin full name")
    args = ap.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    load_dotenv(repo_root)

    try:
        store = PostgresUserStore()
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    try:
        existing = store.count_users()
    except Exception as exc:
        print(f"ERROR: could not read users table — have migrations been applied? ({exc})",
              file=sys.stderr)
        return 2
    if existing > 0:
        print(f"REFUSED: {existing} user(s) already exist. The first admin can only be "
              "created when the users table is empty.\n"
              "Ask an existing admin to create the new admin via POST /auth/register.",
              file=sys.stderr)
        return 1

    email = args.email.strip().lower()
    while True:
        password = getpass.getpass("Admin password (min 10 chars, letters + digits): ")
        confirm = getpass.getpass("Repeat password: ")
        if password != confirm:
            print("Passwords do not match. Try again.")
            continue
        try:
            validate_password(password)
        except ValueError as exc:
            print(f"Password rejected: {exc}")
            continue
        break

    user = User(email=email, name=args.name.strip(), password_hash=hash_password(password),
                role="admin", consent=False)
    store.create(user)
    store.audit(email, "user.create", resource=f"user:{email}")
    print(f"Admin created: {email}. Log in at POST /auth/v2/login.")
    print("Store this password safely — it cannot be recovered, only reset by another admin.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
