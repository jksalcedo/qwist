"""Seed 100% fictional demo users and course content.

Run from the project root:

    python data/seed_demo.py

The script is idempotent: if users already exist it leaves the database alone.
Account passwords are read from per-user environment variables (see .env.example)
and validated against the application password policy before writing.
No real personal data is used.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.errors import ValidationError  # noqa: E402
from app.security import audit, crypto, passwords  # noqa: E402
from app.validation import utc_now  # noqa: E402

SEED_PASSWORD_ENV_VARS = {
    "admin.lira": "PATHRUNNER_SEED_PASSWORD_ADMIN_LIRA",
    "teacher.ana": "PATHRUNNER_SEED_PASSWORD_TEACHER_ANA",
    "teacher.ben": "PATHRUNNER_SEED_PASSWORD_TEACHER_BEN",
    "student.cy": "PATHRUNNER_SEED_PASSWORD_STUDENT_CY",
    "auditor.dana": "PATHRUNNER_SEED_PASSWORD_AUDITOR_DANA",
}

PLACEHOLDER_VALUES = {
    "replace_me_before_seed",
    "replace_me",
    "change_me",
    "changeme",
    "your_password_here",
}

DEMO_USERS = [
    {
        "id": "00000000-0000-4000-8000-000000000001",
        "username": "admin.lira",
        "display_name": "Mira Lira",
        "email": "mira.lira@pathrunner.example",
        "role": "Admin",
    },
    {
        "id": "00000000-0000-4000-8000-000000000002",
        "username": "teacher.ana",
        "display_name": "Ana Reyes",
        "email": "ana.reyes@pathrunner.example",
        "role": "Teacher",
    },
    {
        "id": "00000000-0000-4000-8000-000000000003",
        "username": "teacher.ben",
        "display_name": "Ben Cruz",
        "email": "ben.cruz@pathrunner.example",
        "role": "Teacher",
    },
    {
        "id": "00000000-0000-4000-8000-000000000004",
        "username": "student.cy",
        "display_name": "Cy Santos",
        "email": "cy.santos@pathrunner.example",
        "role": "Student",
    },
    {
        "id": "00000000-0000-4000-8000-000000000005",
        "username": "auditor.dana",
        "display_name": "Dana Flores",
        "email": "dana.flores@pathrunner.example",
        "role": "Auditor",
    },
]

DEMO_COURSES = [
    {
        "id": "10000000-0000-4000-8000-000000000001",
        "title": "Secure Coding Foundations",
        "description": "Input validation, parameterized queries, and safe error handling.",
        "status": "PUBLISHED",
        "owner": "teacher.ana",
        "internal_notes": "Pilot section for SDG 4 outreach. Do not add real learner names.",
        "questions": [
            {
                "prompt": "Which control prevents SQL injection?",
                "options": [
                    "Parameterized queries",
                    "String concatenation",
                    "Client-side validation only",
                ],
                "correct": 0,
            },
            {
                "prompt": "What should an application show when a database query fails?",
                "options": [
                    "A generic error message",
                    "The raw stack trace",
                    "The full SQL statement",
                ],
                "correct": 0,
            },
        ],
    },
    {
        "id": "10000000-0000-4000-8000-000000000002",
        "title": "Cryptography Basics",
        "description": "Symmetric encryption, authenticated modes, and key custody.",
        "status": "DRAFT",
        "owner": "teacher.ana",
        "internal_notes": "Draft pending Admin review. Do not approve as the author.",
        "questions": [
            {
                "prompt": "Which mode provides authenticated encryption?",
                "options": ["GCM", "ECB", "Plain CBC without a MAC"],
                "correct": 0,
            }
        ],
    },
    {
        "id": "10000000-0000-4000-8000-000000000003",
        "title": "Network Defense Essentials",
        "description": "Least privilege, segmentation, and monitoring for small organizations.",
        "status": "PUBLISHED",
        "owner": "teacher.ben",
        "internal_notes": "Owner: Ben Cruz. Approved by Admin.",
        "questions": [
            {
                "prompt": "What does least privilege mean?",
                "options": [
                    "Grant only the access required for the task",
                    "Give every user Admin rights",
                    "Share one root account",
                ],
                "correct": 0,
            }
        ],
    },
    {
        "id": "10000000-0000-4000-8000-000000000004",
        "title": "Incident Response Drills",
        "description": "Tabletop exercises for containment, eradication, and recovery.",
        "status": "DRAFT",
        "owner": "teacher.ben",
        "internal_notes": "Fictional drill scenarios only.",
        "questions": [
            {
                "prompt": "What is the first step after detecting a breach?",
                "options": ["Contain the incident", "Delete the logs", "Ignore the alert"],
                "correct": 0,
            }
        ],
    },
]


def _load_and_validate_seed_passwords(users: list[dict]) -> dict[str, str]:
    """Load per-user seed passwords from environment and validate before DB writes."""
    # Ensure project settings / .env loader has executed before reading os.environ
    get_settings()

    resolved: dict[str, str] = {}
    for user in users:
        username = user["username"]
        env_var = SEED_PASSWORD_ENV_VARS.get(username)
        if not env_var:
            raise ValidationError(f"No seed password variable configured for {username}.")

        raw_value = os.environ.get(env_var, "")
        stripped = raw_value.strip()
        if not stripped or stripped.lower() in PLACEHOLDER_VALUES or "replace_me" in stripped.lower():
            raise ValidationError(
                f"Missing or placeholder value for environment variable {env_var}."
            )

        try:
            passwords.validate_password_policy(
                raw_value,
                username=username,
                display_name=user["display_name"],
            )
        except ValidationError as exc:
            raise ValidationError(f"Password in {env_var} failed policy: {exc}") from exc

        resolved[username] = raw_value

    return resolved


def _insert_user(conn, user: dict, password: str, now: str) -> str:
    role = user["role"]
    existing = conn.execute(
        "SELECT id FROM users WHERE username = ? COLLATE NOCASE",
        (user["username"],),
    ).fetchone()
    user_id = existing["id"] if existing else user["id"]
    password_hash = passwords.hash_password(password)
    encrypted_email = crypto.encrypt_field(user["email"])

    if existing:
        conn.execute(
            """
            UPDATE users
            SET display_name = ?, email_enc = ?, password_hash = ?,
                is_active = 1, must_change_password = 0,
                failed_login_count = 0, locked_until = NULL,
                token_version = token_version + 1, updated_at = ?
            WHERE id = ?
            """,
            (
                user["display_name"],
                encrypted_email,
                password_hash,
                now,
                user_id,
            ),
        )
        conn.execute("DELETE FROM user_roles WHERE user_id = ?", (user_id,))
    else:
        conn.execute(
            """
            INSERT INTO users (
                id, username, display_name, email_enc, password_hash,
                is_active, must_change_password, failed_login_count,
                locked_until, token_version, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, 1, 0, 0, NULL, 0, ?, ?)
            """,
            (
                user_id,
                user["username"],
                user["display_name"],
                encrypted_email,
                password_hash,
                now,
                now,
            ),
        )

    conn.execute(
        "INSERT INTO user_roles (user_id, role_id, granted_at) VALUES (?, ?, ?)",
        (user_id, role, now),
    )
    return user_id


def _insert_course(
    conn, course: dict, owner_id: str, now: str, *, replace_existing: bool = False
) -> None:
    existing = (
        conn.execute("SELECT id FROM courses WHERE id = ?", (course["id"],)).fetchone()
        if replace_existing
        else None
    )
    values = (
        course["title"],
        course["description"],
        course["status"],
        owner_id,
        crypto.encrypt_field(course["internal_notes"]),
        now,
    )
    if existing:
        conn.execute(
            """
            UPDATE courses
            SET title = ?, description = ?, status = ?, owner_id = ?,
                internal_notes_enc = ?, updated_at = ?
            WHERE id = ?
            """,
            (*values, course["id"]),
        )
        conn.execute("DELETE FROM questions WHERE course_id = ?", (course["id"],))
    else:
        conn.execute(
            """
            INSERT INTO courses (
                id, title, description, status, owner_id,
                internal_notes_enc, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (course["id"], *values[:5], now, now),
        )

    for index, question in enumerate(course["questions"], start=1):
        conn.execute(
            """
            INSERT INTO questions (
                id, course_id, prompt, options_json, correct_index,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(
                    uuid.uuid5(
                        uuid.NAMESPACE_URL,
                        f"pathrunner/question/{course['id']}/{index}",
                    )
                ),
                course["id"],
                question["prompt"],
                json.dumps(question["options"], separators=(",", ":")),
                question["correct"],
                owner_id,
                now,
                now,
            ),
        )


def seed_demo(conn, *, force: bool = False) -> list[dict]:
    existing = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
    if existing and int(existing["n"]) > 0 and not force:
        return []

    seed_passwords = _load_and_validate_seed_passwords(DEMO_USERS)
    now = utc_now()
    with db.transaction(conn):
        owner_ids = {
            user["username"]: _insert_user(
                conn, user, seed_passwords[user["username"]], now
            )
            for user in DEMO_USERS
        }
        for course in DEMO_COURSES:
            _insert_course(
                conn,
                course,
                owner_ids[course["owner"]],
                now,
                replace_existing=force,
            )
        audit.append_event(
            conn,
            action="DEMO_SEED" if force else "SYSTEM_INIT",
            resource_type="system",
            decision="ALLOW",
            outcome="SUCCESS",
            reason=(
                "Bundled demo data restored"
                if force
                else "Demo database initialized with fictional data"
            ),
            metadata={"users": len(DEMO_USERS), "courses": len(DEMO_COURSES)},
        )

    return [
        {
            "username": user["username"],
            "role": user["role"],
        }
        for user in DEMO_USERS
    ]


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Seed fictional PathRunner demo data")
    parser.add_argument(
        "--force",
        action="store_true",
        help="Reset bundled demo accounts and courses, preserving other accounts",
    )
    args = parser.parse_args()

    db.init_db()
    with db.open_db() as conn:
        seeded_users = seed_demo(conn, force=args.force)
    if not seeded_users:
        print(
            "Database already contains users; seed skipped. "
            "Use --force to restore demo data."
        )
        return
    print(
        "Restored fictional demo data. Users:"
        if args.force
        else "Seeded fictional demo data. Users:"
    )
    for item in seeded_users:
        print(f"  {item['role']:<8} {item['username']:<15}")


if __name__ == "__main__":
    main()