# Backend API and Flet Integration Contract

## 1. Local setup




```bash
source .venv/bin/activate          # or use .venv/bin/python
cp .env.example .env               # replace fake secrets and seed-password placeholders
python -m app.cli initdb
python -m app.cli seed

Set-Location 'C:\Users\user\Documents\CSPC\qwist\qwist'
$env:PATHRUNNER_DB = 'C:\Users\user\Documents\CSPC\qwist\qwist\data\pathrunner.db'
.\.venv\Scripts\flet.exe run .\main.py
```

If the database already has users but the bundled demo account credentials
need restoring, run `python -m app.cli seed --force`. This resets the bundled
demo accounts and courses (including their passwords and course content), but
leaves other accounts untouched. The direct script also accepts
`python data/seed_demo.py --force`.

Generate real local values:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"        # JWT_SECRET
python -c "import secrets; print(secrets.token_urlsafe(48))"        # AUDIT_KEY
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`.env` is git-ignored. Never commit it or a live `data/*.db` file.

## 2. Demo accounts (100% fictional)

The seed creates the fictional accounts `admin.lira`, `teacher.ana`,
`teacher.ben`, `student.cy`, and `auditor.dana`. Password values are omitted
from this document. The seed reads each account's password from the
corresponding `PATHRUNNER_SEED_PASSWORD_*` variable in the local `.env`; see
`.env.example` for the variable names. Replace every placeholder with a
unique, policy-compliant password before seeding. Placeholder values are
rejected, and passwords are not printed.

`teacher.ana` owns one published course and one draft. `teacher.ben` owns the
same mix, which makes the ownership/IDOR demo and separation-of-duties demo easy.

## 3. Flet wiring pattern

```python
from app import api
from app.errors import AppError

session = api.login(username, password)
page.session.store.set("token", session["token"])   # never store the password
page.session.store.set("user", session["user"])

token = page.session.store.get("token")
courses = api.list_courses(token)
```

Every UI action calls the API with the token. Do not call service functions with
a user ID supplied by the UI, and never trust `has_permission` results computed
in the view. The API opens its own connection, validates the JWT, loads roles and
permissions from SQLite, and enforces the service-layer rule.

Map expected exceptions in the UI:

| Exception | Public message | UI behaviour |
| --- | --- | --- |
| `AuthenticationError` | `Invalid credentials.` | Return to login / ask for password again |
| `AuthorizationError` | `Access denied.` | Show denied banner; do not hide the button as the only control |
| `NotFoundError` | `Resource not found.` | Avoid revealing whether another user's ID exists |
| `ConflictError` | `The request conflicts with the current state.` | Show business-rule message |
| `ValidationError` | `Invalid input.` | Show field-level hint from the form, not the exception |

## 4. API surface

```python
login(username, password) -> {token, expires_at, user, roles, permissions}
logout(token)
me(token) -> {user, roles, permissions, expires_at}
change_password(token, current_password, new_password)

list_roles(token)
list_users(token)
get_user(token, user_id)
reveal_email(token, user_id)                 # requires user:read_pii
create_user(token, *, username, display_name, email, password, role_ids, actor_password)
update_user(token, user_id, *, display_name=None, email=None, actor_password)
set_user_active(token, user_id, *, active, actor_password)
set_user_roles(token, user_id, *, role_ids, actor_password)
reset_password(token, user_id, *, new_password, actor_password)

list_courses(token)
get_course(token, course_id)
create_course(token, *, title, description="", internal_notes=None)
update_course(token, course_id, *, title=None, description=None, internal_notes=None)
delete_course(token, course_id)
approve_course(token, course_id)             # Admin only; not the author
list_questions(token, course_id)
create_question(token, course_id, *, prompt, options, correct_index)
update_question(token, question_id, *, prompt=None, options=None, correct_index=None)
delete_question(token, question_id)
check_answer(token, question_id, option_index) -> {question_id, correct}

list_audit_events(token, *, limit=100, decision=None, action=None)
verify_audit_chain(token)
```

`actor_password` is the signed-in administrator's password, re-entered for
sensitive actions. The API does not accept a target user's password.

## 5. Authorization model

Four roles, 21 permissions, deny-by-default. The matrix lives in
`data/schema.sql` and is exercised by `tests/test_authz_matrix.py`.

| Role | Purpose | Key limits |
| --- | --- | --- |
| Student | Read published courses, play them | No drafts, no writes, no audit |
| Teacher | Create/manage own drafts and questions | No approval, no other owners' drafts, no user administration |
| Admin | Identity lifecycle, approvals, audit verify | No self-role change, no self-deactivation, cannot approve own course |
| Auditor | Read-only audit and metadata | No writes, no PII reveal, no course play |

Central check: `app/rbac.py::has_permission()` joins `user_roles` and
`role_permissions` on every call and requires `users.is_active = 1`. A missing
grant returns `False`. `require_permission()` writes a DENY audit event and raises.

Business rules enforced in services, not views:

- **Full CRUD:** courses and questions have create/read/update/delete. User
  deletion is implemented as deactivation (`is_active = 0`) so the audit trail
  and referential history remain intact; reactivation restores access.
- **Ownership/IDOR:** teachers may only update or delete their own drafts;
  another teacher's draft returns `NotFoundError`.
- **Separation of duties:** only Admin can approve, and the author cannot approve
  their own course (even when the author is an Admin).
- **Last admin:** self-deactivation and self-role-change are blocked; the last
  active Admin cannot be demoted or deactivated.
- **Immediate revocation:** deactivation and password reset increment
  `users.token_version`, invalidating every existing token on the next call.
  Role changes do not invalidate the token; fresh permissions are loaded instead.
- **Re-authentication:** identity changes, role changes, password resets, and PII
  reveal require the actor's password again.

## 6. Authentication and sessions

- bcrypt with per-password salt and cost 12 (`BCRYPT_ROUNDS`).
- Passwords: 12+ characters, at most 72 UTF-8 bytes, at least three character
  classes, offline common-password blocklist, no username/display-name reuse.
- Login failures use the same `Invalid credentials.` message for unknown user,
  wrong password, inactive account, and locked account.
- Lockout after 5 failures for 15 minutes (`LOGIN_MAX_ATTEMPTS`,
  `LOGIN_LOCK_MINUTES`). A dummy bcrypt hash is checked for unknown users to
  reduce timing enumeration.
- JWT HS256, 15-minute TTL (`JWT_TTL_SECONDS`), claims: `sub`, `iat`, `exp`,
  `iss`, `jti`, `tv`. Only `sub` identifies the user; roles are never trusted
  from the token.
- Logout inserts the `jti` into `revoked_tokens`.
- `python -m app.cli verify-chain` checks the audit HMAC chain.

## 7. Data protection

| Field | Classification | Storage |
| --- | --- | --- |
| Course title, description, question prompt/options | Public | Plaintext SQLite |
| Usernames, display names, ownership metadata | Internal | Plaintext, access-controlled |
| User email | Confidential | Fernet ciphertext in `users.email_enc`; masked in lists |
| Course internal notes | Restricted | Fernet ciphertext in `courses.internal_notes_enc`; owner/Admin only |
| Password | Restricted | bcrypt hash only |

`reveal_email()` requires `user:read_pii` (Admin) and writes an audit event. Bulk
user lists always return masked addresses such as `a***@p***.example`.

## 8. Audit chain

`audit_events` stores `prev_hash` and `entry_hmac` (HMAC-SHA256 over the row plus
the previous MAC). `verify_chain()` detects edits, deletions in the middle, and
reordering. Normal `UPDATE`/`DELETE` statements are blocked by triggers.

```bash
python -m app.cli verify-chain
```

Known limitation: deleting the final row is not detectable without an external
anchor; document this in the threat model and keep periodic backups.

## 9. Backup / restore

```bash
python -m app.cli backup backups/pathrunner-$(date +%F).db
python -m app.cli restore backups/pathrunner-2026-12-07.db
```

Backup uses the SQLite online backup API, runs `PRAGMA integrity_check`, and
verifies the audit chain before certifying the file. Restore validates the source
and the restored copy. Backups are git-ignored.

## 10. Tests and reports

```bash
pytest -q
bandit -r . -x ./tests,./.venv -f txt -o security/bandit_report.txt
pip-audit -r requirements.txt > security/pip_audit.txt
```

The suite covers every role against every permission plus IDOR, vertical
escalation, self-escalation, last-admin/self rules, lockout, token tampering,
logout, deactivation, role-change freshness, Fernet-at-rest checks, audit
tampering, metadata redaction, SQL injection, XSS, and backup/restore.

Evidence map for the penetration-test report:

| Test | Backend test(s) |
| --- | --- |
| PT01 SQL injection | `test_sql_injection_login_attempt_fails` |
| PT02 Brute force | `test_lockout_after_repeated_failures` |
| PT03 IDOR / horizontal | `test_horizontal_idor_blocks_other_teachers_draft` |
| PT04 Vertical escalation | `test_vertical_escalation_is_denied_in_the_service_layer` |
| PT05 Forced browsing | `test_vertical_escalation...` (`list_audit_events`), `test_auditor_is_read_only` |
| PT06 Token tampering | `test_token_tampering_is_rejected`, `test_jwt_none_algorithm_is_rejected` |
| PT07 Stale access | `test_deactivation_cuts_access_immediately`, `test_role_change_updates_permissions_without_waiting` |
| PT08 Data at rest | `test_confidential_email_is_encrypted_and_masked`, `test_course_internal_notes_are_encrypted` |
| PT09 Audit tampering | `test_audit_tampering_is_detected`, `test_audit_table_is_append_only_through_normal_sql` |
| PT10 Bad input / XSS | `test_xss_markup_is_rejected`, `test_bad_uuid_is_rejected`, `test_password_policy_blocks_short_common_and_long_passwords` |

## 11. Frontend migration checklist

1. Replace `store.load_state()` / `store.save_state()` with API calls.
2. Keep only the token and the safe user object in Flet session storage.
3. Render `session["permissions"]` to show/hide controls for UX, but still call
   the API and handle `AuthorizationError` for every action.
4. Replace the JSON `auditLog` digest with `verify_audit_chain(token)`.
5. Prompt for the administrator password before role changes, deactivation,
   password reset, and PII reveal.
6. Delete the legacy JSON state file and `ROLE_PERMISSIONS` dictionary once the
   views are migrated, so no parallel authorization path remains.
