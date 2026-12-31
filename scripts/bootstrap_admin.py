"""Idempotently create the initial administrator from environment variables.

Used by the container entrypoint so a fresh deployment needs no manual
``create_user.py`` step. Set ``AEGIS_ADMIN_EMAIL`` and ``AEGIS_ADMIN_PASSWORD``
(optional: ``AEGIS_ADMIN_FULL_NAME``, ``AEGIS_ADMIN_ORG``, ``AEGIS_ADMIN_ROLE``).
If the user already exists this exits 0 without touching the account.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

from sqlalchemy import select  # noqa: E402

from app.db.database import AsyncSessionLocal  # noqa: E402
from app.models.user import User  # noqa: E402
from create_user import create_user  # noqa: E402


async def _user_exists(email: str) -> bool:
    async with AsyncSessionLocal() as db:
        row = (await db.execute(select(User.id).where(User.email == email))).first()
        return row is not None


def main() -> int:
    email = os.environ.get("AEGIS_ADMIN_EMAIL", "").strip()
    password = os.environ.get("AEGIS_ADMIN_PASSWORD", "")
    if not email or not password:
        print("[bootstrap_admin] AEGIS_ADMIN_EMAIL/AEGIS_ADMIN_PASSWORD not set; skipping")
        return 0
    if len(password) < 12:
        raise SystemExit("[bootstrap_admin] AEGIS_ADMIN_PASSWORD must be at least 12 characters")
    if asyncio.run(_user_exists(email)):
        print(f"[bootstrap_admin] user {email} already exists; skipping")
        return 0

    full_name = os.environ.get("AEGIS_ADMIN_FULL_NAME", "Lead Investigator")
    org = os.environ.get("AEGIS_ADMIN_ORG", "Financial Intelligence Unit")
    role = os.environ.get("AEGIS_ADMIN_ROLE", "ADMIN")
    user_id = asyncio.run(create_user(email, full_name, org, role, password))
    print(f"[bootstrap_admin] created {role} user {email} in '{org}' ({user_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
