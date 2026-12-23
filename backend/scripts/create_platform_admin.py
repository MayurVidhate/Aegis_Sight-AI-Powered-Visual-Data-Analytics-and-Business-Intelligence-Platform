from __future__ import annotations

"""
Secure CLI script to create or promote a Platform Super Admin.
Platform admin privileges are never granted via public registration endpoints.

Usage:
    python scripts/create_platform_admin.py --email admin@company.com --name "Platform Admin"
    (prompts securely for password if creating a new user and --password is not supplied)
"""

import argparse
import getpass
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import SessionLocal, engine
from app.models import ActivityLog, User
from app.security import hash_password
from app.services.db_migration import run_schema_migrations


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or promote an Aegis Sight Platform Super Admin.")
    parser.add_argument("--email", required=True, help="Email address for the platform super admin.")
    parser.add_argument("--name", default="Platform Super Admin", help="Display name (for new accounts).")
    parser.add_argument("--password", default=None, help="Password (optional; prompted securely if omitted).")
    args = parser.parse_args()

    email_clean = args.email.strip().lower()
    if "@" not in email_clean:
        print("Error: Please provide a valid email address.", file=sys.stderr)
        return 1

    run_schema_migrations(engine, create_backup=True)

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email_clean).first()
        if user:
            user.is_platform_admin = True
            user.is_active = True
            user.updated_at = datetime.now(timezone.utc)
            db.add(
                ActivityLog(
                    organization_id=None,
                    user_id=user.id,
                    action="platform_admin_granted",
                    resource_type="user",
                    resource_id=str(user.id),
                    description=f"Platform super admin role granted via CLI to {email_clean}.",
                )
            )
            db.commit()
            print(f"Promoted existing user '{email_clean}' (id={user.id}) to Platform Super Admin.")
            return 0

        password = args.password or getpass.getpass("Enter password (min 8 chars, letter + number): ")
        if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
            print("Error: Password must be at least 8 characters and include a letter and a number.", file=sys.stderr)
            return 1

        user = User(
            email=email_clean,
            full_name=args.name.strip() or "Platform Super Admin",
            password_hash=hash_password(password),
            is_active=True,
            is_platform_admin=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db.add(user)
        db.flush()
        db.add(
            ActivityLog(
                organization_id=None,
                user_id=user.id,
                action="platform_admin_created",
                resource_type="user",
                resource_id=str(user.id),
                description=f"Platform super admin account created via CLI for {email_clean}.",
            )
        )
        db.commit()
        print(f"Created Platform Super Admin '{email_clean}' (id={user.id}).")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
