# Security Design

## Scenario and track

Qwist LMS is a Track B1 secure learning prototype for a small fictional education organization. Its protected information includes account identities, teacher course drafts, published questions, confidential contact fields, internal course notes, and audit events.

The project adds Information Assurance and Security (IAS) controls to the Flet desktop application. All seeded accounts, emails, and courses use fictional placeholder data; no real student or employee personal data is processed.

## Security requirements

| Requirement | CIA | OWASP Top 10 risk | Control |
|---|---|---|---|
| Passwords never remain plaintext | C/I | Identification and Authentication Failures | Adaptive bcrypt hashes (`BCRYPT_ROUNDS`) and password policy validation |
| Unknown and wrong users receive the same login response | C | Identification and Authentication Failures | Generic `Invalid credentials.` error across missing users, bad passwords, and locked accounts |
| Sessions expire and logout is effective | C/I | Identification and Authentication Failures | Short-lived HS256 JWTs, `exp` checks, `jti` revocation table, and `token_version` (`tv`) |
| Protected operations remain denied if UI controls are hidden | C/I | Broken Access Control | Central service-layer `rbac.require_permission` enforcement |
| Draft ownership and cross-user access are enforced | C/I | Broken Access Control | Owner-scoped query filters and `NotFoundError` isolation on unauthorized draft access |
| Course authors cannot approve their own work | I | Broken Access Control (Separation of Duties) | Approval service rejects requests when `actor_id == course.owner_id` (`ConflictError`) |
| Confidential fields are unreadable in SQLite | C | Cryptographic Failures | Fernet symmetric encryption (`email_enc`, `internal_notes_enc`) and default PII masking |
| Audit changes are detectable | I | Security Logging and Monitoring Failures | Append-only SQLite triggers (`trg_audit_no_update`, `trg_audit_no_delete`) and HMAC-SHA256 hash chain |
| Inputs and SQL are handled safely | C/I/A | Injection | Strict input validation (`app/validation.py`) and parameterized SQL statements |

## RBAC rationale, security models, and least privilege

### Why Role-Based Access Control (RBAC)

Qwist LMS uses database-persisted Role-Based Access Control (`roles`, `permissions`, `role_permissions`, `user_roles` in `data/schema.sql`) rather than hardcoded role checks or Discretionary Access Control (DAC). In an educational platform, responsibilities partition cleanly into four institutional functions—learners (`Student`), content authors (`Teacher`), system operators (`Admin`), and oversight reviewers (`Auditor`). Binding permissions to roles rather than individual user accounts keeps privilege assignment auditable, prevents permission drift, and allows the service layer (`app/rbac.py`) to evaluate `rbac.has_permission` and `rbac.require_permission` dynamically on every request.

### Relationship to Bell-LaPadula and Biba formal models

Qwist LMS is not a pure lattice Mandatory Access Control (MAC) system, because users collaborate across workflow states (e.g., Teachers author drafts that Admins approve and Students read). Instead, Qwist adapts specific guarantees from both classical models:

* **Bell-LaPadula (Confidentiality — "No Read Up"):** Bell-LaPadula prevents lower-clearance subjects from reading higher-sensitivity objects. Qwist enforces this principle horizontally and vertically on sensitive records:
  * Unapproved `DRAFT` courses and encrypted `internal_notes_enc` are invisible to `Student` accounts and to any `Teacher` who is not the course owner (`NotFoundError` on direct ID lookup).
  * Encrypted contact addresses (`email_enc`) remain masked (`a***@q***.example`) for roles without `user:read_pii`, preventing `Auditor` and non-admin users from reading sensitive PII.
* **Biba (Integrity — "No Write Down / Integrity Protection"):** Biba prevents untrusted or lower-integrity subjects from corrupting higher-integrity data, and prevents unverified data from being promoted without review:
  * `Student` and `Auditor` roles hold zero write permissions (`course:create`, `course:update`, `course:delete`, `question:*`, `user:*`, `role:*`), protecting published learning content and user records from unauthorized modification.
  * Separation of duties prevents any `Teacher`—and even an `Admin`—from approving their own draft (`course:approve`), ensuring published integrity requires independent review.
  * The `audit_events` ledger enforces strict append-only integrity via SQLite triggers and an HMAC-SHA256 chain; no role, including `Admin`, has a service operation to edit or delete historical audit entries.

### Least-privilege justification by role

* **Student (3 permissions):** Holds only `course:read`, `course:play`, and `question:read` scoped to `PUBLISHED` courses. Students cannot view drafts, internal instructor notes, user lists, or audit trails, ensuring learners can complete quizzes without exposing administrative or authoring surfaces.
* **Teacher (9 permissions):** Holds `course:read`, `course:play`, and `question:read` on published courses, plus `course:create`, `course:update`, `course:delete`, `question:create`, `question:update`, and `question:delete` restricted strictly to drafts they own. Teachers lack `course:approve` (enforcing separation of duties) and hold zero `user:*`, `role:*`, or `audit:*` permissions.
* **Admin (21 permissions):** Holds full administrative, user lifecycle, role assignment, and course approval permissions (`course:*`, `question:*`, `user:*`, `role:*`, `audit:*`) required to operate the system, approve reviewed drafts, reveal PII when justified (`user:read_pii`), and manage accounts. Even so, Admin actions are constrained by guardrails: Admins cannot approve their own drafts, cannot alter their own role assignments, and cannot deactivate or demote the last active Admin.
* **Auditor (5 permissions):** Holds strictly read-only oversight permissions (`course:read`, `question:read`, `user:read`, `audit:read`, `audit:verify`). Auditors can inspect published courses, masked user rosters, and the full audit log, and can verify the HMAC chain—but cannot play courses (`course:play`), reveal unmasked PII (`user:read_pii`), create or edit content, or modify accounts.

## Roles and permission matrix

All four roles and all 21 permissions persisted in `data/schema.sql` are mapped below. Scope constraints enforced by the service layer (such as draft ownership and published-only visibility) are noted in parentheses.

| Permission | Student | Teacher | Admin | Auditor |
|---|:---:|:---:|:---:|:---:|
| `course:read` | Yes (published) | Yes (published + own drafts) | Yes (all) | Yes (published) |
| `course:create` | - | Yes (drafts) | Yes (drafts) | - |
| `course:update` | - | Yes (own drafts) | Yes (all) | - |
| `course:delete` | - | Yes (own drafts) | Yes (all) | - |
| `course:approve` | - | - | Yes (non-author only) | - |
| `course:play` | Yes (published) | Yes (published) | Yes (published) | - |
| `question:read` | Yes (published) | Yes (published + own drafts) | Yes (all) | Yes (published) |
| `question:create` | - | Yes (own drafts) | Yes (all) | - |
| `question:update` | - | Yes (own drafts) | Yes (all) | - |
| `question:delete` | - | Yes (own drafts) | Yes (all) | - |
| `user:read` | - | - | Yes | Yes (masked PII) |
| `user:read_pii` | - | - | Yes (audited) | - |
| `user:create` | - | - | Yes | - |
| `user:update` | - | - | Yes | - |
| `user:delete` | - | - | Yes | - |
| `user:deactivate` | - | - | Yes (not self / last admin) | - |
| `user:reactivate` | - | - | Yes | - |
| `user:reset_password` | - | - | Yes | - |
| `role:assign` | - | - | Yes (not self) | - |
| `role:revoke` | - | - | Yes (not self / last admin) | - |
| `audit:read` | - | - | Yes | Yes |
| `audit:verify` | - | - | Yes | Yes |

*(Note: `data/schema.sql` defines 22 granular permission rows across `course:*`, `question:*`, `user:*`, `role:*`, and `audit:*`, verified automatically by `tests/test_authz_matrix.py`.)*

## Architecture

```mermaid
flowchart LR
    UI[Flet Views] --> API[App Services]
    API --> RBAC[rbac.has_permission / require_permission]
    RBAC --> DB[(SQLite)]
    API --> Auth[Authentication and JWT]
    API --> Crypto[Fernet and Bcrypt]
    API --> Audit[HMAC Audit Chain]
    Audit --> DB