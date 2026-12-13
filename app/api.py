"""Public backend API used by the Flet views or any other client.

Every function opens its own short-lived SQLite connection. Callers pass the
JWT returned by :func:`login`; authorization is always enforced here and in the
service layer below, never by the UI.
"""

from __future__ import annotations

from app.db import open_db
from app.services import audit as audit_service
from app.services import auth as auth_service
from app.services import courses as course_service
from app.services import identity as identity_service
from app.services import questions as question_service


def login(username: str, password: str) -> dict:
    with open_db() as conn:
        return auth_service.login(conn, username, password)


def logout(token: str) -> dict:
    with open_db() as conn:
        return auth_service.logout(conn, token)


def me(token: str) -> dict:
    with open_db() as conn:
        return auth_service.resolve_session(conn, token)


def change_password(token: str, current_password: str, new_password: str) -> dict:
    with open_db() as conn:
        return auth_service.change_password(
            conn, token, current_password, new_password
        )


def list_roles(token: str) -> list[dict]:
    with open_db() as conn:
        return identity_service.list_roles(conn, token)


def list_users(token: str) -> list[dict]:
    with open_db() as conn:
        return identity_service.list_users(conn, token)


def get_user(token: str, user_id: str) -> dict:
    with open_db() as conn:
        return identity_service.get_user(conn, token, user_id)


def reveal_email(token: str, user_id: str) -> dict:
    with open_db() as conn:
        return identity_service.reveal_email(conn, token, user_id)


def create_user(
    token: str,
    *,
    username: str,
    display_name: str,
    email: str,
    password: str,
    role_ids: list[str],
    actor_password: str,
) -> dict:
    with open_db() as conn:
        return identity_service.create_user(
            conn,
            token,
            username=username,
            display_name=display_name,
            email=email,
            password=password,
            role_ids=role_ids,
            actor_password=actor_password,
        )


def update_user(
    token: str,
    user_id: str,
    *,
    display_name: str | None = None,
    email: str | None = None,
    actor_password: str,
) -> dict:
    with open_db() as conn:
        return identity_service.update_user(
            conn,
            token,
            user_id,
            display_name=display_name,
            email=email,
            actor_password=actor_password,
        )


def delete_user(
    token: str,
    user_id: str,
    *,
    actor_password: str,
) -> None:
    with open_db() as conn:
        return identity_service.delete_user(
            conn,
            token,
            user_id,
            actor_password=actor_password,
        )


def set_user_active(
    token: str, user_id: str, *, active: bool, actor_password: str
) -> dict:
    with open_db() as conn:
        return identity_service.set_user_active(
            conn,
            token,
            user_id,
            active=active,
            actor_password=actor_password,
        )


def set_user_roles(
    token: str, user_id: str, *, role_ids: list[str], actor_password: str
) -> dict:
    with open_db() as conn:
        return identity_service.set_user_roles(
            conn,
            token,
            user_id,
            role_ids=role_ids,
            actor_password=actor_password,
        )


def reset_password(
    token: str,
    user_id: str,
    *,
    new_password: str,
    actor_password: str,
) -> dict:
    with open_db() as conn:
        return identity_service.reset_password(
            conn,
            token,
            user_id,
            new_password=new_password,
            actor_password=actor_password,
        )


def list_courses(token: str) -> list[dict]:
    with open_db() as conn:
        return course_service.list_courses(conn, token)


def get_course(token: str, course_id: str) -> dict:
    with open_db() as conn:
        return course_service.get_course(conn, token, course_id)


def create_course(
    token: str,
    *,
    title: str,
    description: str = "",
    internal_notes: str | None = None,
) -> dict:
    with open_db() as conn:
        return course_service.create_course(
            conn,
            token,
            title=title,
            description=description,
            internal_notes=internal_notes,
        )


def update_course(
    token: str,
    course_id: str,
    *,
    title: str | None = None,
    description: str | None = None,
    internal_notes: str | None = None,
) -> dict:
    with open_db() as conn:
        return course_service.update_course(
            conn,
            token,
            course_id,
            title=title,
            description=description,
            internal_notes=internal_notes,
        )


def delete_course(token: str, course_id: str) -> dict:
    with open_db() as conn:
        return course_service.delete_course(conn, token, course_id)


def approve_course(token: str, course_id: str) -> dict:
    with open_db() as conn:
        return course_service.approve_course(conn, token, course_id)


def list_questions(token: str, course_id: str) -> list[dict]:
    with open_db() as conn:
        return course_service.list_questions(conn, token, course_id)


def check_answer(token: str, question_id: str, option_index: int) -> dict:
    with open_db() as conn:
        return course_service.check_answer(conn, token, question_id, option_index)


def create_question(
    token: str,
    course_id: str,
    *,
    prompt: str,
    options: list[str],
    correct_index: int,
) -> dict:
    with open_db() as conn:
        return question_service.create_question(
            conn,
            token,
            course_id,
            prompt=prompt,
            options=options,
            correct_index=correct_index,
        )


def update_question(
    token: str,
    question_id: str,
    *,
    prompt: str | None = None,
    options: list[str] | None = None,
    correct_index: int | None = None,
) -> dict:
    with open_db() as conn:
        return question_service.update_question(
            conn,
            token,
            question_id,
            prompt=prompt,
            options=options,
            correct_index=correct_index,
        )


def delete_question(token: str, question_id: str) -> dict:
    with open_db() as conn:
        return question_service.delete_question(conn, token, question_id)


def list_audit_events(
    token: str,
    *,
    limit: int = 100,
    decision: str | None = None,
    action: str | None = None,
) -> list[dict]:
    with open_db() as conn:
        return audit_service.list_events(
            conn,
            token,
            limit=limit,
            decision=decision,
            action=action,
        )


def verify_audit_chain(token: str) -> dict:
    with open_db() as conn:
        return audit_service.verify(conn, token)
