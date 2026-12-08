# Security Design

## Scenario and track

PathRunner LMS is a Track B1 secure learning prototype for a small fictional
education organization. Its protected information includes account identities,
teacher course drafts, published questions, confidential contact fields,
internal course notes, and audit events.

The project adds IAS security controls to the Flet application. No real student
or employee information is used.

## Security requirements

| Requirement | CIA | OWASP risk | Control |
|---|---|---|---|
| Passwords never remain plaintext | C/I | Identification and Authentication Failures | Bcrypt hashes and validation |
| Unknown and wrong users receive the same login response | C | Identification and Authentication Failures | Generic authentication error |
| Sessions expire and logout is effective | C/I | Identification and Authentication Failures | HS256 JWT, expiry, JTI, revocation |
| Protected operations remain denied if UI controls are hidden | C/I | Broken Access Control | Central service-layer permission check |
| Draft ownership and cross-user access are enforced | C/I | Broken Access Control | Owner and permission checks |
| Course authors cannot approve their own work | I | Separation of duties | Approval service rejects author |
| Confidential fields are unreadable in SQLite | C | Cryptographic Failures | Fernet field encryption |
| Audit changes are detectable | I | Security Logging and Monitoring Failures | HMAC chain and append-only triggers |
| Inputs and SQL are handled safely | C/I/A | Injection | Validation and parameterized queries |

## Roles and permission matrix

Four roles and 21 permissions are stored in `data/schema.sql`.

| Permission | Student | Teacher | Admin | Auditor |
|---|:---:|:---:|:---:|:---:|
| course read/play | read/play | read/play | read/play | read |
| course create/update/delete | - | own drafts | yes | - |
| course approve | - | - | yes | - |
| question read/create/update/delete | read | own drafts | yes | read |
| user read/reveal PII/create/update | - | - | yes | list only |
| deactivate/reactivate/reset password | - | - | yes | - |
| assign/revoke role | - | - | yes | - |
| read/verify audit | - | - | yes | yes |

`Auditor` is intentionally read-only and cannot reveal PII or create or play
courses.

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
```

The Flet views build the interface, but authorization decisions occur in the
service layer. SQLite stores roles, permissions, resources, encrypted fields,
JWT revocations, and audit events.

## Data model and classification

| Field or resource | Classification | Handling |
|---|---|---|
| Username, display name | Internal | Validated and displayed |
| Email | Restricted/confidential | Fernet encrypted in `email_enc` |
| Password | Restricted credential | Bcrypt hash only |
| JWT | Restricted credential | Returned to the active session; not stored in audit logs |
| Course content | Internal | Permission and visibility checks |
| Course internal notes | Confidential | Fernet encrypted |
| Audit actor, action, timestamp | Internal | Who/what/when/outcome; metadata is redacted |
| Audit HMAC key | Restricted secret | Environment variable; never in SQLite or source |

## Ownership and separation of duties

- Course update and deletion require the owner and the matching permission.
- A Teacher can create and maintain only a draft they own.
- Published courses are read by permitted users and played by eligible roles.
- A draft author cannot approve the draft. A separate Admin must approve it.
- The last active Admin cannot be removed or demoted.
- An administrator cannot change their own role assignments.
- Permission and role changes are recalculated from live database state.

## Authentication, sessions, and key handling

Bcrypt generates per-password salts and adaptive hashes. Password length and
character requirements are enforced by validation. Login failures use a generic
authentication error and configurable lockout counters.

JWTs contain `sub`, `iat`, `exp`, `iss`, `jti`, and `tv`; they do not contain
roles or permissions. The service layer decodes them, verifies issuer/signature/
expiry, checks revocation, and reloads active roles and permissions.

`JWT_SECRET`, `AUDIT_KEY`, and `FERNET_KEY` come from the environment.
JWT and audit secrets must be independent. Local setup uses `env.example`
with fake values. A key loss prevents encrypted fields or signed audit entries
from being correctly processed and is handled as an incident.
