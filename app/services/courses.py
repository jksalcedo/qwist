"""Course resource services with ownership and separation-of-duties rules.

Visibility:
* Student: published courses only.
* Teacher: own courses plus published courses.
* Admin/Auditor: all courses (Auditor is read-only).

Ownership: a Teacher may only modify/delete their own drafts. Approval is
blocked for the course author, even if that author is an Admin.
"""

from __future__ import annotations

import sqlite3
import uuid

from app import db, rbac
from app.errors import ConflictError, NotFoundError
from app.security import audit, crypto
from app.serializers import public_course, public_question
from app.services import auth
from app.validation import clean_text, clean_uuid, utc_now


def _actor_role(session: dict) -> str | None:
    return ",".join(session["roles"]) or None


def _has(session: dict, permission: str) -> bool:
    return permission in session["permissions"]


def _can_see_all(session: dict) -> bool:
    return _has(session, "course:approve") or _has(session, "audit:read")


def _can_see_course(session: dict, row: sqlite3.Row) -> bool:
    if _can_see_all(session):
        return True
    if row["status"] == "PUBLISHED":
        return True
    return row["owner_id"] == session["user_id"]


def _get_course_row(conn: sqlite3.Connection, course_id: str) -> sqlite3.Row:
    course_id = clean_uuid(course_id, field="course id")
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if row is None:
        raise NotFoundError()
    return row


def _get_visible_course(
    conn: sqlite3.Connection, session: dict, course_id: str
) -> sqlite3.Row:
    row = _get_course_row(conn, course_id)
    if not _can_see_course(session, row):
        raise NotFoundError()
    return row


def list_courses(conn: sqlite3.Connection, token: str) -> list[dict]:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:read",
        action="COURSE_LIST",
        resource_type="course",
    )

    if _can_see_all(session):
        rows = conn.execute("SELECT * FROM courses ORDER BY updated_at DESC").fetchall()
    elif _has(session, "course:create"):
        rows = conn.execute(
            """
            SELECT * FROM courses
            WHERE status = 'PUBLISHED' OR owner_id = ?
            ORDER BY updated_at DESC
            """,
            (session["user_id"],),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM courses WHERE status = 'PUBLISHED' ORDER BY updated_at DESC"
        ).fetchall()

    is_admin = _has(session, "course:approve")
    return [
        public_course(
            row,
            include_internal=is_admin or row["owner_id"] == session["user_id"],
        )
        for row in rows
    ]


def get_course(conn: sqlite3.Connection, token: str, course_id: str) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:read",
        action="COURSE_READ",
        resource_type="course",
        resource_id=course_id,
    )
    row = _get_visible_course(conn, session, course_id)
    include_internal = row["owner_id"] == session["user_id"] or _has(
        session, "course:approve"
    )
    return public_course(row, include_internal=include_internal)


def create_course(
    conn: sqlite3.Connection,
    token: str,
    *,
    title: str,
    description: str = "",
    internal_notes: str | None = None,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:create",
        action="COURSE_CREATE",
        resource_type="course",
    )
    title = clean_text(title, field="title", max_length=120)
    description = clean_text(
        description,
        field="description",
        min_length=0,
        max_length=2000,
        multiline=True,
    )
    notes_enc = (
        crypto.encrypt_field(
            clean_text(
                internal_notes,
                field="internal notes",
                min_length=0,
                max_length=4000,
                multiline=True,
            )
        )
        if internal_notes
        else None
    )

    course_id = str(uuid.uuid4())
    now = utc_now()
    with db.transaction(conn):
        conn.execute(
            """
            INSERT INTO courses (
                id, title, description, status, owner_id,
                internal_notes_enc, created_at, updated_at
            ) VALUES (?, ?, ?, 'DRAFT', ?, ?, ?, ?)
            """,
            (
                course_id,
                title,
                description,
                session["user_id"],
                notes_enc,
                now,
                now,
            ),
        )
        audit.append_event(
            conn,
            action="COURSE_CREATE",
            resource_type="course",
            resource_id=course_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Course draft created",
        )
    row = _get_course_row(conn, course_id)
    return public_course(row, include_internal=True)


def update_course(
    conn: sqlite3.Connection,
    token: str,
    course_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    internal_notes: str | None = None,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:update",
        action="COURSE_UPDATE",
        resource_type="course",
        resource_id=course_id,
    )
    row = _get_visible_course(conn, session, course_id)
    is_admin = _has(session, "course:approve")
    if row["owner_id"] != session["user_id"] and not is_admin:
        # Return 404 rather than 403 so IDs cannot be probed for existence.
        raise NotFoundError()
    if row["status"] != "DRAFT" and not is_admin:
        raise ConflictError("Published courses can only be changed by an Admin.")

    new_title = (
        clean_text(title, field="title", max_length=120)
        if title is not None
        else row["title"]
    )
    new_description = (
        clean_text(
            description,
            field="description",
            min_length=0,
            max_length=2000,
            multiline=True,
        )
        if description is not None
        else row["description"]
    )
    if internal_notes is not None:
        notes_enc = crypto.encrypt_field(
            clean_text(
                internal_notes,
                field="internal notes",
                min_length=0,
                max_length=4000,
                multiline=True,
            )
        )
    else:
        notes_enc = row["internal_notes_enc"]

    with db.transaction(conn):
        conn.execute(
            """
            UPDATE courses
            SET title = ?, description = ?, internal_notes_enc = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_title, new_description, notes_enc, utc_now(), row["id"]),
        )
        audit.append_event(
            conn,
            action="COURSE_UPDATE",
            resource_type="course",
            resource_id=row["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Course metadata updated",
        )
    return public_course(_get_course_row(conn, row["id"]), include_internal=True)


def delete_course(
    conn: sqlite3.Connection, token: str, course_id: str
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:delete",
        action="COURSE_DELETE",
        resource_type="course",
        resource_id=course_id,
    )
    row = _get_visible_course(conn, session, course_id)
    is_admin = _has(session, "course:approve")
    if row["owner_id"] != session["user_id"] and not is_admin:
        raise NotFoundError()
    if row["status"] == "PUBLISHED" and not is_admin:
        raise ConflictError("Published courses can only be deleted by an Admin.")

    with db.transaction(conn):
        conn.execute("DELETE FROM courses WHERE id = ?", (row["id"],))
        audit.append_event(
            conn,
            action="COURSE_DELETE",
            resource_type="course",
            resource_id=row["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Course deleted",
        )
    return {"ok": True, "deleted": row["id"]}


def approve_course(
    conn: sqlite3.Connection, token: str, course_id: str
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:approve",
        action="COURSE_APPROVE",
        resource_type="course",
        resource_id=course_id,
    )
    row = _get_course_row(conn, course_id)
    if row["owner_id"] == session["user_id"]:
        audit.append_event(
            conn,
            action="COURSE_APPROVE",
            resource_type="course",
            resource_id=row["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="DENY",
            outcome="DENIED",
            reason="Author cannot approve their own course",
        )
        raise ConflictError("You cannot approve a course you authored.")
    if row["status"] != "DRAFT":
        raise ConflictError("Only draft courses can be approved.")

    with db.transaction(conn):
        conn.execute(
            "UPDATE courses SET status = 'PUBLISHED', updated_at = ? WHERE id = ?",
            (utc_now(), row["id"]),
        )
        audit.append_event(
            conn,
            action="COURSE_APPROVE",
            resource_type="course",
            resource_id=row["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Course approved for publication",
        )
    return public_course(_get_course_row(conn, row["id"]), include_internal=True)


def list_questions(
    conn: sqlite3.Connection, token: str, course_id: str
) -> list[dict]:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "question:read",
        action="QUESTION_LIST",
        resource_type="course",
        resource_id=course_id,
    )
    course = _get_visible_course(conn, session, course_id)
    rows = conn.execute(
        "SELECT * FROM questions WHERE course_id = ? ORDER BY created_at, id",
        (course["id"],),
    ).fetchall()
    include_answer = (
        course["owner_id"] == session["user_id"] or _has(session, "course:approve")
    )
    return [public_question(row, include_answer=include_answer) for row in rows]


def check_answer(
    conn: sqlite3.Connection,
    token: str,
    question_id: str,
    option_index: int,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "course:play",
        action="ANSWER_CHECK",
        resource_type="question",
        resource_id=question_id,
    )
    question_id = clean_uuid(question_id, field="question id")
    row = conn.execute(
        """
        SELECT q.*, c.status AS course_status
        FROM questions q JOIN courses c ON c.id = q.course_id
        WHERE q.id = ?
        """,
        (question_id,),
    ).fetchone()
    if row is None or row["course_status"] != "PUBLISHED":
        raise NotFoundError()
    if isinstance(option_index, bool) or not isinstance(option_index, int):
        raise NotFoundError()
    return {
        "question_id": question_id,
        "correct": option_index == row["correct_index"],
    }
