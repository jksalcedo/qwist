"""Seed 100% fictional demo users and course content.

Run from the project root:

    python data/seed_demo.py

The script is idempotent: if users already exist it leaves the database alone.
Demo passwords are intentionally documented in the README for the instructor.
No real personal data is used.
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import db  # noqa: E402
from app.security import audit, crypto, passwords  # noqa: E402
from app.validation import utc_now  # noqa: E402

DEMO_PASSWORD = {
    "Admin": "Admin#Path2026!",
    "Teacher": "Teacher#Path2026!",
    "Student": "Student#Path2026!",
    "Auditor": "Auditor#Path2026!",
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


def _insert_user(conn, user: dict, now: str) -> None:
    role = user["role"]
    password = DEMO_PASSWORD[role]
    conn.execute(
        """
        INSERT INTO users (
            id, username, display_name, email_enc, password_hash,
            is_active, must_change_password, failed_login_count,
            locked_until, token_version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, 1, 0, 0, NULL, 0, ?, ?)
        """,
        (
            user["id"],
            user["username"],
            user["display_name"],
            crypto.encrypt_field(user["email"]),
            passwords.hash_password(password),
            now,
            now,
        ),
    )
    conn.execute(
        "INSERT INTO user_roles (user_id, role_id, granted_at) VALUES (?, ?, ?)",
        (user["id"], role, now),
    )


def _insert_course(conn, course: dict, owner_id: str, now: str) -> None:
    conn.execute(
        """
        INSERT INTO courses (
            id, title, description, status, owner_id,
            internal_notes_enc, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            course["id"],
            course["title"],
            course["description"],
            course["status"],
            owner_id,
            crypto.encrypt_field(course["internal_notes"]),
            now,
            now,
        ),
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


def seed_demo(conn) -> list[dict]:
    existing = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()
    if existing and int(existing["n"]) > 0:
        return []

    now = utc_now()
    with db.transaction(conn):
        for user in DEMO_USERS:
            _insert_user(conn, user, now)
        owner_ids = {
            user["username"]: user["id"] for user in DEMO_USERS
        }
        for course in DEMO_COURSES:
            _insert_course(conn, course, owner_ids[course["owner"]], now)
        audit.append_event(
            conn,
            action="SYSTEM_INIT",
            resource_type="system",
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Demo database initialized with fictional data",
            metadata={"users": len(DEMO_USERS), "courses": len(DEMO_COURSES)},
        )

    return [
        {
            "username": user["username"],
            "role": user["role"],
            "password": DEMO_PASSWORD[user["role"]],
        }
        for user in DEMO_USERS
    ]


def main() -> None:
    db.init_db()
    with db.open_db() as conn:
        credentials = seed_demo(conn)
    if not credentials:
        print("Database already contains users; seed skipped.")
        return
    print("Seeded fictional demo data. Demo credentials:")
    for item in credentials:
        print(f"  {item['role']:<8} {item['username']:<15} {item['password']}")


if __name__ == "__main__":
    main()
