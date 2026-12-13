```markdown
# IT Security Policy and Data Privacy Compliance

**Document ID:** QWIST-POL-001  
**Version:** 1.0  
**Effective Date:** 2026-04-15  
**Owner:** Qwist LMS Project Team (Track B1)  
**Applicable Standard:** Republic Act No. 10173 (Philippine Data Privacy Act of 2012) and its Implementing Rules and Regulations (IRR)

---

## 1. Purpose and scope

This policy establishes mandatory information security and data privacy controls for **Qwist PathRunner LMS**, a desktop learning management prototype built with Python 3.12, Flet, and SQLite. It governs:

- All user roles (`Student`, `Teacher`, `Admin`, `Auditor`) and service accounts operating on the application.
- All data stores, including the primary SQLite database (`QWIST_DB`), encrypted database backups, audit logs, and runtime environment configuration (`.env`).
- All administrative, authoring, gameplay, auditing, backup, and incident-response activities performed on the platform.

Because Qwist LMS is an academic security prototype, **only 100% fictional identities, email addresses (`@qwist.example`), and simulated educational content may be stored in the system**. Real student, faculty, or employee personal data is strictly prohibited.

---

## 2. Governance and separation of duties

1. **Deny-by-Default Authorization:** Every protected service operation must explicitly verify caller identity and permissions via `app/rbac.py` (`require_permission`). Access is denied unless an active role in SQLite grants the required permission.
2. **Service-Layer Enforcement:** Security controls must reside in the backend service layer (`app/services/`). Hiding buttons or views in the Flet user interface (`app/views/`) is a usability convenience only and shall never be relied upon as an access control.
3. **Separation of Duties (Content Approval):** No user—including an Administrator—may approve a course draft that they authored. A separate Administrator must review and approve the draft before its status changes from `DRAFT` to `PUBLISHED`.
4. **Administrative Safeguards:**
   - Administrators cannot modify their own role assignments or deactivate their own accounts.
   - The system must always retain at least one active `Admin` account; any action that would remove or deactivate the final active Admin is blocked.
   - Sensitive administrative operations (role assignment/revocation, account activation/deactivation, password resets, and PII unmasking) require explicit re-authentication with the acting Administrator's password.
5. **Independent Audit Oversight:** The `Auditor` role is strictly read-only. Auditors may inspect published courses, masked user rosters, and audit logs, and may verify the audit hash chain, but cannot create or modify content, alter user accounts, or reveal unmasked PII.

---

## 3. Passwords and authentication policy

1. **Credential Storage:** User passwords must be hashed using adaptive **bcrypt** (`app/security/passwords.py`) with per-user random salts and a configured work factor (`BCRYPT_ROUNDS >= 12` in production; `>= 10` in automated test suites). Plaintext passwords must never be written to SQLite, logs, error messages, or version control.
2. **Password Complexity and Hygiene:** All user-chosen and seeded passwords must:
   - Meet minimum length (`>= 12` characters) and character diversity requirements (uppercase, lowercase, digit, and special character).
   - Not contain the user's `username` or `display_name`.
   - Reject default or placeholder strings (such as `replace_me_before_seed`) during database seeding (`data/seed_demo.py`).
3. **Forced Password Rotation:** Accounts created or reset by an Administrator with `must_change_password = 1` must complete a password change before accessing any menu, studio, gameplay, administration, or audit screen.
4. **Anti-Enumeration and Brute-Force Lockout:**
   - Failed authentication attempts due to an unknown username, incorrect password, inactive account, or active lockout must return the exact same generic error message (`Invalid credentials.`).
   - After `LOGIN_MAX_ATTEMPTS` consecutive failed attempts (default: `5`), the account is automatically locked for `LOGIN_LOCK_MINUTES` (default: `15` minutes). During lockout, even the correct password is rejected.
5. **Account Deactivation:** Deactivated accounts (`is_active = 0`) are immediately barred from authenticating and lose access to any previously issued session tokens.

---

## 4. Session management policy

1. **Token Format and Claims:** Authenticated sessions use short-lived HS256 JSON Web Tokens (`app/security/tokens.py`) signed with `JWT_SECRET`. Tokens carry only minimal claims (`sub`, `iat`, `exp`, `iss`, `jti`, and `tv`) and **must never embed role names or permission lists**.
2. **Live Database Revalidation:** On every protected request, `auth.resolve_session` verifies the token signature, issuer, and expiration (`exp`), confirms that `jti` is not present in `revoked_tokens`, reloads the user row from SQLite to confirm `is_active == 1` and `token_version == tv`, and resolves current permissions from `user_roles` and `role_permissions`.
3. **Immediate Revocation:**
   - **Logout:** Calling `auth.logout` records the token's `jti` in `revoked_tokens`, immediately invalidating that token.
   - **Privilege or Status Change:** Changing a user's password, resetting their password, changing their roles, or deactivating their account increments `token_version` in SQLite, immediately invalidating all active sessions for that user.

---

## 5. Data classification and handling standard

All information processed by Qwist LMS is categorized into four handling tiers:

| Tier | Definition | Examples in Qwist LMS | Mandatory Handling Controls |
|---|---|---|---|
| **Public** | Approved educational content intended for all authenticated learners | Published `courses` (`title`, `description`) and `questions` (`prompt`, `options_json`) | Accessible to all roles holding `course:read` / `question:read`; playable via `course:play` |
| **Internal** | Operational records and unapproved drafts restricted to authorized staff | `DRAFT` courses, user `username`, `display_name`, role assignments, `is_active` status | Drafts restricted to owner and Admins; user lists restricted to `Admin` and `Auditor` |
| **Confidential** | Personal contact data and sensitive instructional notes | `users.email_enc`, `courses.internal_notes_enc`, `audit_events` records | Encrypted at rest in SQLite using Fernet (`FERNET_KEY`); emails masked by default; PII unmasking requires `user:read_pii` + password re-entry + audit event |
| **Restricted** | Authentication credentials, active tokens, and cryptographic keys | `password_hash`, plaintext passwords, active JWTs, `JWT_SECRET`, `AUDIT_KEY`, `FERNET_KEY`, `PATHRUNNER_SEED_PASSWORD_*` | Passwords bcrypt-hashed only; keys stored solely in runtime environment variables (`.env`); never logged, committed to Git, or displayed in UI |

### Redaction and logging hygiene

- Audit metadata (`metadata_json`) and exception handlers must scrub sensitive keys (`password`, `token`, `secret`, `email`, `notes`) before persistence or display.
- User-facing errors must remain generic and must never expose SQL statements, file paths, stack traces, or cryptographic details.

---

## 6. Cryptographic key and backup management

1. **Key Separation:** `JWT_SECRET` (session signing), `AUDIT_KEY` (HMAC audit chain), and `FERNET_KEY` (field-level encryption) must be independent, high-entropy secrets generated per environment. Reusing the same secret across purposes is prohibited.
2. **Source Control Hygiene:** `.env` files containing real secrets must remain excluded via `.gitignore`. Only `.env.example` containing obvious non-working placeholders may be committed.
3. **Validated Backup and Restore:**
   - Backups created via `python -m app.cli backup` must run `PRAGMA integrity_check` and `audit.verify_chain` prior to exporting, refusing to package a corrupted database or broken audit trail.
   - Restores executed via `python -m app.cli restore` must validate the backup artifact's SQLite integrity and HMAC audit chain before replacing the target database.
4. **Key Custody:** Because `email_enc` and `internal_notes_enc` are encrypted with `FERNET_KEY`, authorized operators must store an offline recovery copy of `FERNET_KEY` and `AUDIT_KEY` separately from database backups so encrypted fields remain recoverable after hardware failure.

---

## 7. Security logging and monitoring

1. **Mandatory Auditable Events:** The system records append-only audit entries (`app/security/audit.py`) for:
   - Login successes and failures (including lockouts and unknown usernames)
   - Session logouts
   - Access control denials (`decision = 'DENY'`) across service operations
   - Course creation, updates, deletion, and approval
   - User creation, profile updates, activation/deactivation, password changes/resets, role assignments/revocations, and PII email reveals (`user:read_pii`)
   - Database initialization and demo seeding
2. **Tamper-Evident Controls:**
   - Database triggers (`trg_audit_no_update` and `trg_audit_no_delete` in `data/schema.sql`) block SQL `UPDATE` and `DELETE` statements on `audit_events`.
   - Each entry computes `entry_hash = HMAC-SHA256(AUDIT_KEY, canonical_payload || prev_hash)`.
   - Administrators and Auditors verify chain integrity on demand via the Audit Log screen (**Verify chain**) or CLI (`python -m app.cli verify-chain`).

---

## 8. Incident and data breach response procedure

In the event of suspected unauthorized access, credential compromise, audit chain failure, or loss/exposure of cryptographic keys, the team shall execute the following eight-step response procedure in accordance with **RA 10173** and **NPC Circular 16-03 (Personal Data Breach Management)**:

1. **Detect and Record:** Identify the anomaly (e.g., failed `verify-chain`, repeated lockout spikes, or unauthorized PII access) and record the discovery timestamp, affected accounts, and initial indicators in an incident log without altering `audit_events`.
2. **Contain:** Immediately deactivate compromised accounts via User Management (`user:deactivate`, which increments `token_version` and revokes active sessions), lock exposed interfaces, and isolate the affected host or database file.
3. **Preserve Evidence:** Create a read-only forensic copy of the SQLite database (`QWIST_DB`) and export the current `audit_events` state before performing any recovery or key rotation.
4. **Internal Escalation:** Notify the designated Data Protection Officer (DPO), project owner, and course instructor immediately upon confirmation of a security incident.
5. **Triage and Impact Assessment:** Determine whether personal data (such as decrypted email addresses or account identities) was accessed or exfiltrated, whether `FERNET_KEY` or `JWT_SECRET` was compromised, and whether the incident meets the mandatory notification threshold under NPC rules (sensitive personal information or information enabling identity fraud acquired by an unauthorized person).
6. **Regulatory and Data Subject Notification (72-Hour Rule):** If the incident constitutes a notifiable personal data breach under RA 10173 and NPC Circular 16-03, submit an initial breach notification to the **National Privacy Commission (NPC)** and notify affected data subjects **within seventy-two (72) hours** of discovery, detailing the nature of the breach, personal data involved, and containment measures taken. *(Note: In this academic prototype, all seeded records are fictional, and the 72-hour workflow is documented and rehearsed to satisfy RA 10173 compliance requirements.)*
7. **Eradicate and Recover:** Rotate compromised secrets (`JWT_SECRET`, `FERNET_KEY`, `AUDIT_KEY`), force password resets (`must_change_password = 1`) for affected accounts, restore from a verified backup (`python -m app.cli restore`) if database integrity was impacted, and confirm `verify-chain` passes.
8. **Post-Incident Review:** Conduct a root-cause review, update `docs/threat_model_and_risks.md` and automated regression tests (`tests/`), and document lessons learned.

---

## 9. RA 10173 (Philippine Data Privacy Act) compliance mapping

| DPA Principle / Security Measure | Qwist LMS System Control | Verification Evidence |
|---|---|---|
| **Transparency** (Sec. 11) | Clear documentation of roles, data handling, and audit logging in `README.md`, `docs/security_design.md`, and this policy | `README.md`, `docs/security_design.md`, and live demo walkthrough |
| **Legitimate Purpose** (Sec. 11) | Data processing strictly limited to fictional educational course delivery, role administration, and security auditing | `docs/security_design.md` (Scenario and track) and `data/seed_demo.py` |
| **Proportionality** (Sec. 11) | Deny-by-default RBAC with 4 least-privilege roles; `email_enc` masked by default and gated behind `user:read_pii` | `data/schema.sql`, `tests/test_authz_matrix.py`, and `app/views/users_view.py` |
| **Data Minimization** (Sec. 11) | Schema collects only fields required for authentication, authorization, course delivery, and auditing; no unnecessary personal identifiers | `data/schema.sql` and `app/validation.py` |
| **Confidentiality** (Sec. 20) | Adaptive bcrypt password hashing, Fernet encryption for `email_enc` and `internal_notes_enc`, masked PII display, and secret redaction | `app/security/crypto.py`, `app/security/passwords.py`, and `tests/test_and_pentest.py` (`test_pt08_data_at_rest_encrypted_and_no_plaintext_secrets`) |
| **Integrity** (Sec. 20) | Parameterized SQL queries, strict input validation, separation of duties on course approval, and append-only HMAC-SHA256 audit chain | `app/security/audit.py`, `tests/test_and_pentest.py` (`test_pt01_sql_injection_login`, `test_g7_pt09_audit_completeness_and_tamper_detection`) |
| **Availability** (Sec. 20) | Last-active-Admin lockout protection, SQLite `PRAGMA integrity_check`, and chain-verified CLI backup and restore commands | `app/cli.py` (`backup` / `restore` / `verify-chain`), `app/services/identity.py`, and `tests/test_and_pentest.py` (`test_g6_admin_safeguards_no_self_escalation_or_self_role_change`) |
| **Accountability** (Sec. 21) | Every login, denial, approval, PII reveal, and identity change recorded with actor, timestamp, resource, decision, and outcome | `app/security/audit.py`, `app/views/audit_view.py`, and `tests/test_and_pentest.py` (`test_g7_pt09_audit_completeness_and_tamper_detection`) |
| **Organizational, Physical & Technical Security** (Sec. 20) | Written access control, password/session management, key custody, and 72-hour NPC breach response procedures | `docs/policy_and_compliance.md` (Sections 1–8) and `.env.example` secret isolation |