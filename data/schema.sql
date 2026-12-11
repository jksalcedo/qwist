-- PathRunner LMS - CS 319 secure access control schema.
-- Roles, permissions, resource tables, and tamper-evident audit storage.
-- All application SQL is parameterized; this file contains static DDL/DML only.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS roles (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS permissions (
    id          TEXT PRIMARY KEY,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id       TEXT NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id TEXT NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE IF NOT EXISTS users (
    id                   TEXT PRIMARY KEY,
    username             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    display_name         TEXT NOT NULL,
    email_enc            TEXT NOT NULL,
    password_hash        TEXT NOT NULL,
    is_active            INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 0 CHECK (must_change_password IN (0, 1)),
    failed_login_count   INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
    locked_until         TEXT,
    token_version        INTEGER NOT NULL DEFAULT 0 CHECK (token_version >= 0),
    created_at           TEXT NOT NULL,
    updated_at           TEXT NOT NULL,
    last_login_at        TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_active ON users(is_active);

CREATE TABLE IF NOT EXISTS user_roles (
    user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role_id    TEXT NOT NULL REFERENCES roles(id) ON DELETE RESTRICT,
    granted_at TEXT NOT NULL,
    PRIMARY KEY (user_id, role_id)
);

CREATE INDEX IF NOT EXISTS idx_user_roles_role ON user_roles(role_id);

CREATE TABLE IF NOT EXISTS courses (
    id                 TEXT PRIMARY KEY,
    title              TEXT NOT NULL,
    description        TEXT NOT NULL DEFAULT '',
    status             TEXT NOT NULL DEFAULT 'DRAFT'
                       CHECK (status IN ('DRAFT', 'PUBLISHED', 'ARCHIVED')),
    owner_id           TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    internal_notes_enc TEXT,
    created_at         TEXT NOT NULL,
    updated_at         TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_courses_owner ON courses(owner_id);
CREATE INDEX IF NOT EXISTS idx_courses_status ON courses(status);

CREATE TABLE IF NOT EXISTS questions (
    id            TEXT PRIMARY KEY,
    course_id     TEXT NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    prompt        TEXT NOT NULL,
    options_json  TEXT NOT NULL,
    correct_index INTEGER NOT NULL CHECK (correct_index >= 0),
    created_by    TEXT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_questions_course ON questions(course_id);

-- Append-only audit log. The HMAC chain makes silent edits detectable even
-- if an attacker has direct database access. Triggers block normal UPDATE and
-- DELETE paths; verify_chain() still detects tampering if a trigger is dropped.
CREATE TABLE IF NOT EXISTS audit_events (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    actor_user_id  TEXT,
    actor_role     TEXT,
    action         TEXT NOT NULL,
    resource_type  TEXT NOT NULL,
    resource_id    TEXT,
    decision       TEXT NOT NULL CHECK (decision IN ('ALLOW', 'DENY')),
    outcome        TEXT NOT NULL,
    reason         TEXT NOT NULL DEFAULT '',
    metadata_json  TEXT NOT NULL DEFAULT '{}',
    prev_hash      TEXT NOT NULL,
    entry_hmac     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_events(ts);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_events(actor_user_id);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_events(action);

CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit log is append-only');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_events
BEGIN
    SELECT RAISE(ABORT, 'audit log is append-only');
END;

-- JWT IDs revoked on logout. Rows can be pruned after expires_at.
CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti        TEXT PRIMARY KEY,
    user_id    TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_revoked_expiry ON revoked_tokens(expires_at);

-- ---------------------------------------------------------------------------
-- Roles
-- ---------------------------------------------------------------------------
INSERT OR IGNORE INTO roles (id, name, description) VALUES
    ('Student', 'Student', 'Reads published courses and plays approved content.'),
    ('Teacher', 'Teacher', 'Creates and maintains own course drafts and questions.'),
    ('Admin',   'Admin',   'Manages identities and roles; approves courses.'),
    ('Auditor', 'Auditor', 'Read-only access to content metadata and the audit trail.');

-- ---------------------------------------------------------------------------
-- Permissions (21 resource:action permissions)
-- ---------------------------------------------------------------------------
INSERT OR IGNORE INTO permissions (id, description) VALUES
    ('course:read',            'View courses permitted by visibility rules'),
    ('course:create',          'Create a course draft'),
    ('course:update',          'Edit an owned course draft'),
    ('course:delete',          'Delete an owned course draft'),
    ('course:approve',         'Approve a draft for publication (separation of duties)'),
    ('course:play',            'Play published course content'),
    ('question:read',          'View questions permitted by course visibility'),
    ('question:create',        'Add a question to an owned draft'),
    ('question:update',        'Edit a question in an owned draft'),
    ('question:delete',        'Delete a question from an owned draft'),
    ('user:read',              'List user accounts without personal data'),
    ('user:read_pii',          'Reveal encrypted confidential user fields'),
    ('user:create',            'Create a user account'),
    ('user:update',            'Update user profile metadata'),
    ('user:delete',            'Delete a user account'),
    ('user:deactivate',        'Deactivate a user account'),
    ('user:reactivate',        'Reactivate a user account'),
    ('user:reset_password',    'Reset another user password'),
    ('role:assign',            'Assign roles to another user'),
    ('role:revoke',            'Revoke roles from another user'),
    ('audit:read',             'Read the audit trail'),
    ('audit:verify',           'Verify the audit HMAC chain');

-- ---------------------------------------------------------------------------
-- Role-to-permission matrix (deny by default; anything absent is denied)
-- ---------------------------------------------------------------------------
INSERT OR IGNORE INTO role_permissions (role_id, permission_id) VALUES
    -- Student: read published content only; can play approved courses.
    ('Student', 'course:read'),
    ('Student', 'course:play'),
    ('Student', 'question:read'),

    -- Teacher: owns drafts; cannot approve (separation of duties).
    ('Teacher', 'course:read'),
    ('Teacher', 'course:create'),
    ('Teacher', 'course:update'),
    ('Teacher', 'course:delete'),
    ('Teacher', 'course:play'),
    ('Teacher', 'question:read'),
    ('Teacher', 'question:create'),
    ('Teacher', 'question:update'),
    ('Teacher', 'question:delete'),

    -- Admin: identity lifecycle, approvals, audit verification.
    ('Admin', 'course:read'),
    ('Admin', 'course:create'),
    ('Admin', 'course:update'),
    ('Admin', 'course:delete'),
    ('Admin', 'course:approve'),
    ('Admin', 'course:play'),
    ('Admin', 'question:read'),
    ('Admin', 'question:create'),
    ('Admin', 'question:update'),
    ('Admin', 'question:delete'),
    ('Admin', 'user:read'),
    ('Admin', 'user:read_pii'),
    ('Admin', 'user:create'),
    ('Admin', 'user:update'),
    ('Admin', 'user:delete'),
    ('Admin', 'user:deactivate'),
    ('Admin', 'user:reactivate'),
    ('Admin', 'user:reset_password'),
    ('Admin', 'role:assign'),
    ('Admin', 'role:revoke'),
    ('Admin', 'audit:read'),
    ('Admin', 'audit:verify'),

    -- Auditor: read-only, no PII, no mutation, no course play.
    ('Auditor', 'course:read'),
    ('Auditor', 'question:read'),
    ('Auditor', 'user:read'),
    ('Auditor', 'audit:read'),
    ('Auditor', 'audit:verify');
