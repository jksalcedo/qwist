"""Question resource services. Questions inherit their course ownership."""

from __future__ import annotations

import json
import sqlite3
import uuid

from app import db, rbac
from app.errors import ConflictError, NotFoundError
from app.security import audit
from app.serializers import public_question
from app.services import auth
from app.validation import (
    clean_correct_index,
    clean_options,
    clean_text,
    clean_uuid,
    utc_now,
)


def _actor_role(session: dict) -> str | None:
    return ",".join(session["roles"]) or None


def _course_for_write(
    conn: sqlite3.Connection, session: dict, course_id: str
) -> sqlite3.Row:
    course_id = clean_uuid(course_id, field="course id")
    course = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        raise NotFoundError()
    is_admin = "course:approve" in session["permissions"]
    if course["owner_id"] != session["user_id"] and not is_admin:
        raise NotFoundError()
    if course["status"] != "DRAFT" and not is_admin:
        raise ConflictError("Questions in a published course require an Admin.")
    return course


def _question_row(
    conn: sqlite3.Connection, question_id: str
) -> tuple[sqlite3.Row, sqlite3.Row]:
    question_id = clean_uuid(question_id, field="question id")
    question = conn.execute(
        "SELECT * FROM questions WHERE id = ?", (question_id,)
    ).fetchone()
    if question is None:
        raise NotFoundError()
    course = conn.execute(
        "SELECT * FROM courses WHERE id = ?", (question["course_id"],)
    ).fetchone()
    if course is None:
        raise NotFoundError()
    return question, course


def create_question(
    conn: sqlite3.Connection,
    token: str,
    course_id: str,
    *,
    prompt: str,
    options: list[str],
    correct_index: int,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "question:create",
        action="QUESTION_CREATE",
        resource_type="course",
        resource_id=course_id,
    )
    course = _course_for_write(conn, session, course_id)
    prompt = clean_text(prompt, field="question prompt", max_length=500)
    options = clean_options(options)
    correct_index = clean_correct_index(correct_index, len(options))

    question_id = str(uuid.uuid4())
    now = utc_now()
    with db.transaction(conn):
        conn.execute(
            """
            INSERT INTO questions (
                id, course_id, prompt, options_json, correct_index,
                created_by, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                question_id,
                course["id"],
                prompt,
                json.dumps(options, separators=(",", ":")),
                correct_index,
                session["user_id"],
                now,
                now,
            ),
        )
        audit.append_event(
            conn,
            action="QUESTION_CREATE",
            resource_type="question",
            resource_id=question_id,
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Question added to draft course",
            metadata={"course_id": course["id"]},
        )
    row = conn.execute(
        "SELECT * FROM questions WHERE id = ?", (question_id,)
    ).fetchone()
    if row is None:
        raise NotFoundError()
    return public_question(row, include_answer=True)


def update_question(
    conn: sqlite3.Connection,
    token: str,
    question_id: str,
    *,
    prompt: str | None = None,
    options: list[str] | None = None,
    correct_index: int | None = None,
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "question:update",
        action="QUESTION_UPDATE",
        resource_type="question",
        resource_id=question_id,
    )
    question, course = _question_row(conn, question_id)
    _course_for_write(conn, session, course["id"])

    new_prompt = (
        clean_text(prompt, field="question prompt", max_length=500)
        if prompt is not None
        else question["prompt"]
    )
    if options is not None:
        new_options = clean_options(options)
    else:
        try:
            new_options = json.loads(question["options_json"])
        except (TypeError, ValueError) as exc:
            raise NotFoundError() from exc
    if correct_index is not None:
        new_correct = clean_correct_index(correct_index, len(new_options))
    else:
        new_correct = int(question["correct_index"])
        if new_correct >= len(new_options):
            raise ConflictError("Correct answer is out of range for the new options.")
    if (
        prompt is None
        and options is None
        and correct_index is None
    ):
        raise ConflictError("No changes were supplied.")

    with db.transaction(conn):
        conn.execute(
            """
            UPDATE questions
            SET prompt = ?, options_json = ?, correct_index = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_prompt,
                json.dumps(new_options, separators=(",", ":")),
                new_correct,
                utc_now(),
                question["id"],
            ),
        )
        audit.append_event(
            conn,
            action="QUESTION_UPDATE",
            resource_type="question",
            resource_id=question["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Question updated in draft course",
            metadata={"course_id": course["id"]},
        )
    row = conn.execute(
        "SELECT * FROM questions WHERE id = ?", (question["id"],)
    ).fetchone()
    if row is None:
        raise NotFoundError()
    return public_question(row, include_answer=True)


def delete_question(
    conn: sqlite3.Connection, token: str, question_id: str
) -> dict:
    session = auth.resolve_session(conn, token)
    rbac.require_permission(
        conn,
        session["user_id"],
        "question:delete",
        action="QUESTION_DELETE",
        resource_type="question",
        resource_id=question_id,
    )
    question, course = _question_row(conn, question_id)
    _course_for_write(conn, session, course["id"])

    with db.transaction(conn):
        conn.execute("DELETE FROM questions WHERE id = ?", (question["id"],))
        audit.append_event(
            conn,
            action="QUESTION_DELETE",
            resource_type="question",
            resource_id=question["id"],
            actor_user_id=session["user_id"],
            actor_role=_actor_role(session),
            decision="ALLOW",
            outcome="SUCCESS",
            reason="Question deleted from draft course",
            metadata={"course_id": course["id"]},
        )
    return {"ok": True, "deleted": question["id"]}
