"""Field-level data classification registry.

Every persisted field that carries user data is labelled here. The labels drive
masking, encryption, and access-control decisions in the service layer.
"""

from __future__ import annotations

PUBLIC = "Public"
INTERNAL = "Internal"
CONFIDENTIAL = "Confidential"
RESTRICTED = "Restricted"

FIELD_CLASSIFICATION: dict[tuple[str, str], str] = {
    # Public catalog metadata.
    ("courses", "title"): PUBLIC,
    ("courses", "description"): PUBLIC,
    ("courses", "status"): PUBLIC,
    ("questions", "prompt"): PUBLIC,
    ("questions", "options_json"): PUBLIC,
    # Internal operational metadata.
    ("courses", "owner_id"): INTERNAL,
    ("questions", "created_by"): INTERNAL,
    ("users", "username"): INTERNAL,
    ("users", "display_name"): INTERNAL,
    ("users", "is_active"): INTERNAL,
    # Confidential: encrypted at rest, masked in bulk responses.
    ("users", "email"): CONFIDENTIAL,
    # Restricted: encrypted at rest or non-reversible.
    ("courses", "internal_notes"): RESTRICTED,
    ("users", "password_hash"): RESTRICTED,
}

ENCRYPTED_FIELDS = {
    ("users", "email"): "email_enc",
    ("courses", "internal_notes"): "internal_notes_enc",
}


def classification_of(table: str, field: str) -> str:
    return FIELD_CLASSIFICATION.get((table, field), RESTRICTED)
