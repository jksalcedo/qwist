"""Administrative CLI.

Examples:
    python -m app.cli initdb
    python -m app.cli seed
    python -m app.cli verify-chain
    python -m app.cli backup backups/pathrunner-2026-12-07.db
    python -m app.cli restore backups/pathrunner-2026-12-07.db
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys

from app import config, db
from app.errors import AppError
from app.security import audit
from app.services import backup


def _verify_chain() -> int:
    if not config.db_path().is_file():
        print("Database not found. Run: python -m app.cli initdb", file=sys.stderr)
        return 2
    try:
        with db.open_db() as conn:
            result = audit.verify_chain(conn)
    except sqlite3.OperationalError:
        print(
            "Database not initialized. Run: python -m app.cli initdb",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PathRunner LMS administration")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("initdb", help="Create tables, roles, permissions, and triggers")
    seed_parser = sub.add_parser(
        "seed", help="Insert fictional demo users and courses"
    )
    seed_parser.add_argument(
        "--force",
        action="store_true",
        help="Reset bundled demo accounts and courses, preserving other accounts",
    )
    sub.add_parser("verify-chain", help="Recompute the audit HMAC chain")

    backup_parser = sub.add_parser("backup", help="Create a consistent database backup")
    backup_parser.add_argument("destination")

    restore_parser = sub.add_parser("restore", help="Restore a validated backup")
    restore_parser.add_argument("source")
    restore_parser.add_argument("--destination", default=None)

    args = parser.parse_args(argv)

    try:
        if args.command == "initdb":
            db.init_db()
            print("Database schema initialized.")
            return 0
        if args.command == "seed":
            db.init_db()
            from data.seed_demo import seed_demo

            with db.open_db() as conn:
                credentials = seed_demo(conn, force=args.force)
            if not credentials:
                print(
                    "Database already contains users; seed skipped. "
                    "Use --force to restore demo data."
                )
            else:
                print(
                    "Restored fictional demo data. Users:"
                    if args.force
                    else "Seeded fictional demo data. Users:"
                )
                for item in credentials:
                    print(
                        f"{item['role']:<8} {item['username']:<15}"
                    )
            return 0
        if args.command == "verify-chain":
            return _verify_chain()
        if args.command == "backup":
            print(json.dumps(backup.backup_database(args.destination), indent=2))
            return 0
        if args.command == "restore":
            print(
                json.dumps(
                    backup.restore_database(
                        args.source, destination=args.destination
                    ),
                    indent=2,
                )
            )
            return 0
    except AppError as exc:
        print(f"error: {exc.public_message}", file=sys.stderr)
        return 2
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
