"""Add someone before they've signed in, or change an existing account's name or role.
They sign in with Google like everyone else; this just sets up their row ahead of time.

Run from backend\\:
    python scripts\\create_user.py student@uww.edu "Student Name" --role student
    python scripts\\create_user.py nine@uww.edu "Dr. Nine" --admin          admin

Usually you don't need this: anyone can sign in, admins change roles on the Admin page,
and ADMIN_EMAILS in .env makes the first admins.
"""

import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))  # so "from db..." works

from sqlalchemy import select  # noqa: E402

from db.models import User  # noqa: E402
from db.session import SessionLocal  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description="Add an account ahead of time, or change its name or role.")
    parser.add_argument("email")
    parser.add_argument("name")
    parser.add_argument("--role", choices=("user", "student", "admin"))
    parser.add_argument("--admin", action="store_true", help="make this account an admin")
    args = parser.parse_args()

    if args.admin and args.role:
        parser.error("--admin cannot be combined with --role")

    email = args.email.strip().lower()
    role = "admin" if args.admin else args.role or "user"
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email)
            db.add(user)
        user.name = args.name
        user.role = role
        db.commit()
    print(f"Saved {email} as {role}. They can sign in with Google now.")


if __name__ == "__main__":
    main()
