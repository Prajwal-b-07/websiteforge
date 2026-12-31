"""
Secure CLI script to create or promote an ADMIN user for WebsiteForge.

Usage:
    python scripts/create_admin.py --email admin@example.com --full-name "Platform Admin"
    # Or via environment variables:
    # ADMIN_EMAIL=... ADMIN_PASSWORD=... ADMIN_FULL_NAME=... python scripts/create_admin.py
"""

import argparse
import asyncio
import getpass
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from app.database import AsyncSessionLocal
from app.models.user import User, UserRole
from app.utils.security import hash_password


async def create_or_promote_admin(email: str, password: str, full_name: str) -> None:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")

    async with AsyncSessionLocal() as db:
        res = await db.execute(select(User).where(User.email == email))
        user = res.scalar_one_or_none()

        if user:
            user.role = UserRole.ADMIN.value
            user.is_active = True
            user.hashed_password = hash_password(password)
            user.failed_login_attempts = 0
            user.locked_until = None
            if full_name:
                user.full_name = full_name
            await db.commit()
            print(f"Promoted existing user '{email}' to ADMIN.")
        else:
            user = User(
                email=email,
                hashed_password=hash_password(password),
                full_name=full_name or "Administrator",
                role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(user)
            await db.commit()
            print(f"Created new ADMIN user '{email}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote a WebsiteForge ADMIN user.")
    parser.add_argument("--email", default=os.getenv("ADMIN_EMAIL"))
    parser.add_argument("--password", default=os.getenv("ADMIN_PASSWORD"))
    parser.add_argument("--full-name", default=os.getenv("ADMIN_FULL_NAME", "Administrator"))
    args = parser.parse_args()

    email = args.email or input("Admin Email: ").strip()
    if not email or "@" not in email:
        print("Error: valid email address is required.", file=sys.stderr)
        sys.exit(1)

    password = args.password
    if not password:
        password = getpass.getpass("Admin Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Password: ")
        if password != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            sys.exit(1)

    if len(password) < 8:
        print("Error: password must be at least 8 characters.", file=sys.stderr)
        sys.exit(1)

    asyncio.run(create_or_promote_admin(email=email, password=password, full_name=args.full_name))


if __name__ == "__main__":
    main()
