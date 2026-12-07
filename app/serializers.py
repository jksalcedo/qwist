"""Safe serializers for API responses.

Encrypted confidential fields are decrypted only in memory and are masked
unless the caller holds ``user:read_pii``.
"""

from __future__ import annotations

import sqlite3

from app.security.crypto import decrypt_field
from app.validation import mask_email


def public_user(
    row: sqlite3.Row,
    roles: list[str],
    *,
    reveal_pii: bool = False,
) -> dict:
    raw_email = decrypt_field(row["email_enc"]) or ""
    email = raw_email if reveal_pii else mask_email(raw_email)
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "email": email,
        "email_masked": not reveal_pii,
        "is_active": bool(row["is_active"]),
        "must_change_password": bool(row["must_change_password"]),
        "roles": roles,
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
    }


def public_course(row: sqlite3.Row, *, include_internal: bool = False) -> dict:
    data = {
        "id": row["id"],
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "owner_id": row["owner_id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_internal:
        data["internal_notes"] = decrypt_field(row["internal_notes_enc"])
    return data


def public_question(row: sqlite3.Row, *, include_answer: bool = True) -> dict:
    import json

    try:
        options = json.loads(row["options_json"])
    except (TypeError, ValueError):
        options = []
    data = {
        "id": row["id"],
        "course_id": row["course_id"],
        "prompt": row["prompt"],
        "options": options,
        "created_by": row["created_by"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    if include_answer:
        data["correct_index"] = row["correct_index"]
    return data


def public_audit(row: sqlite3.Row) -> dict:
    import json

    try:
        metadata = json.loads(row["metadata_json"])
    except (TypeError, ValueError):
        metadata = {}
    return {
        "id": row["id"],
        "ts": row["ts"],
        "actor_user_id": row["actor_user_id"],
        "actor_role": row["actor_role"],
        "action": row["action"],
        "resource_type": row["resource_type"],
        "resource_id": row["resource_id"],
        "decision": row["decision"],
        "outcome": row["outcome"],
        "reason": row["reason"],
        "metadata": metadata,
    }
