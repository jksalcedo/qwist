# Threat Model and Risk Register

## Assets

- Usernames, display names, and encrypted email addresses
- Password hashes and login state
- JWT sessions and role assignments
- Courses, questions, and internal notes
- Audit events and the audit HMAC key
- SQLite database and backups

## Data flow diagram

```mermaid
flowchart LR
    Users[Human users] -->|credentials and actions| Flet[Flet interface]
    Flet -->|validated inputs| Services[Application services]
    Services -->|parameterized SQL| SQLite[(SQLite database)]
    Services -->|JWT and permission checks| RBAC[RBAC engine]
    Services -->|plaintext in memory| Crypto[Fernet field crypto]
    Services --> Audit[Append-only HMAC audit]
    Audit --> SQLite
    Admin[Administrator] -->|backup/restore CLI| Recovery[Backup and restore]
    Recovery --> SQLite
```

Trust boundaries include the Flet/user boundary, service/database boundary,
environment secret boundary, and administrator/backup boundary.

## STRIDE by boundary

| Boundary | Threat | STRIDE class | Primary control |
|---|---|---|---|
| Human to Flet | Fake identity or stolen credentials | Spoofing | Password hash login and lockout |
| Flet to service | Direct calls bypassing interface controls | Elevation of privilege | Central service-layer authorization |
| Flet to service | Forged or replayed token | Spoofing | Signature, issuer, expiry and JTI checks |
| Service to SQLite | SQL injection | Tampering | Parameterized queries |
| User to resource | IDOR or horizontal escalation | Elevation of privilege | Ownership checks |
| Role administration | Unauthorized role escalation | Elevation of privilege | Admin permission and self-role restrictions |
| Audit to database | Audit editing or deletion | Tampering | HMAC chain and append-only triggers |
| Application to environment | Key exposure | Information disclosure | Environment-only keys and fake `.env.example` |
| Database and backups | Sensitive data at rest | Information disclosure | Fernet encryption and backup permissions |
| Application availability | Corruption or account lockout | Denial of service | Integrity checks, backup and restore |

## Risk register

Scoring: likelihood (1-5) x impact (1-5). High is 15-25, medium 8-14, low 1-7.

| ID | Risk | L | I | Score | Treatment/control | Test/proof |
|---|---|---:|---:|---:|---|---|
| R1 | SQL injection in login/search fields | 3 | 5 | 15 | Parameterized statements and validation | PT01 |
| R2 | Account brute force | 4 | 4 | 16 | Generic errors and lockout | PT02 |
| R3 | One user reads another user's record | 3 | 5 | 15 | Ownership and resource checks | PT03 |
| R4 | Student calls Admin function directly | 3 | 5 | 15 | Central require_permission | PT04 |
| R5 | Protected page/function is opened anonymously | 3 | 4 | 12 | Session resolution before protected route | PT05 |
| R6 | Tampered or replayed JWT | 3 | 5 | 15 | Signed short-lived token plus revocation | PT06 |
| R7 | Deactivation does not invalidate existing session | 2 | 5 | 10 | Live user-active and token-version checks | PT07 |
| R8 | Confidential fields are exposed in SQLite | 3 | 5 | 15 | Fernet encryption; masked PII | PT08 |
| R9 | Audit row is changed or deleted | 3 | 5 | 15 | HMAC chain and append-only triggers | PT09 |
| R10 | Bad input crashes or leaks internals | 4 | 3 | 12 | Validation and generic errors | PT10 |
| R11 | Admin removes last active Admin | 2 | 5 | 10 | Active-admin count safeguard | Identity test |
| R12 | User assigns themselves a stronger role | 3 | 5 | 15 | Self-role and actor reauthentication rules | Identity test |
| R13 | Course author approves own draft | 2 | 5 | 10 | Separate author and approver check | Course separation test |
| R14 | Encrypted data cannot be recovered after key loss | 2 | 5 | 10 | Separate key custody and key-loss recovery procedure | BIA restore test |
| R15 | Database corruption | 2 | 5 | 10 | SQLite integrity check and validated backup | BIA backup/restore |
