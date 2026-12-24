"""Fill APU NEXT with one linked demo world, or take it out again.

Run from the backend folder, after the database is migrated (alembic upgrade head):

    python scripts/seed_demo_world.py                      # 32 students, 6 companies and everything they touch
    python scripts/seed_demo_world.py --student you@x.com  # also a peer mock interview request to your real student account
    python scripts/seed_demo_world.py --remove             # take every demo record out again

Seeding replaces any demo records that are already there, including those from the
older seed_dashboard_demo.py and seed_career_support_demo.py scripts. Real accounts
and records are never changed.

Every demo student and company can sign in with one shared password. Put it in
backend/.env as DEMO_ACCOUNT_PASSWORD (at least 8 characters). The list of demo
logins is printed at the end and written to backend/DEMO_ACCOUNTS.md; the password
is never printed or written anywhere.
"""
import argparse
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from sqlalchemy.orm import Session  # noqa: E402

from app import demo_world, main  # noqa: E402

ACCOUNTS_FILE = BACKEND / "DEMO_ACCOUNTS.md"


def run(remove_only: bool = False, student_email: str | None = None) -> None:
    main.Base.metadata.create_all(main.engine)
    main.ensure_database_columns()
    with Session(main.engine) as db:
        if remove_only:
            removed = demo_world.remove(db, main, main.UPLOAD_DIR)
            if removed:
                print("Removed the demo records: " + ", ".join(f"{count} {name}" for name, count in removed.items()) + ".")
            else:
                print("There were no demo records to remove.")
            ACCOUNTS_FILE.unlink(missing_ok=True)
            return
        password = os.getenv(demo_world.PASSWORD_ENV, "")
        if len(password) < 8:
            raise SystemExit(
                f"{demo_world.PASSWORD_ENV} is not set. Add a line like {demo_world.PASSWORD_ENV}=your-demo-password "
                "(at least 8 characters) to backend/.env, then run this again."
            )
        print("Seeding the demo world (this takes a few seconds while each password is hashed)...")
        result = demo_world.seed(db, main, password, main.UPLOAD_DIR, main.recompute, peer_request_for=student_email)
    ACCOUNTS_FILE.write_text(demo_world.accounts_markdown(result), encoding="utf-8")
    print()
    print(demo_world.accounts_table(result))
    print()
    print("Added " + ", ".join(f"{count} {name}" for name, count in result.counts.items()) + ".")
    for note in result.notes:
        print(note)
    print(f"Every demo account signs in with the {demo_world.PASSWORD_ENV} password from backend/.env.")
    print(f"The same list is in {ACCOUNTS_FILE.name}.")


def main_cli() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--student", help="email of your real student account, to receive a demo peer mock interview request")
    parser.add_argument("--remove", action="store_true", help="remove every demo record")
    args = parser.parse_args()
    run(remove_only=args.remove, student_email=args.student)


if __name__ == "__main__":
    main_cli()
