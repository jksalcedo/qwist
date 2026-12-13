# Threat Model and Risk Register

## Assets

- Usernames, display names, and Fernet-encrypted email addresses (`users.email_enc`)
- Adaptive bcrypt password hashes, lockout counters, and account status (`users.password_hash`, `is_active`, `token_version`)
- Short-lived HS256 JWT sessions, revocation entries (`revoked_tokens`), and RBAC assignments (`user_roles`, `role_permissions`)
- Courses, quiz questions, approval states, and encrypted instructor notes (`courses.internal_notes_enc`)
- Append-only audit events (`audit_events`) and cryptographic keys (`JWT_SECRET`, `AUDIT_KEY`, `FERNET_KEY`)
- SQLite database file (`QWIST_DB`) and validated CLI backup archives

## Data flow diagram and trust boundaries

```mermaid
flowchart LR
    subgraph TB1["Trust Boundary 1: Untrusted User / UI Input"]
        Users[Human users]
        Flet[Flet desktop views]
        Users -->|credentials and UI actions| Flet
    end

    subgraph TB2["Trust Boundary 2: Application & Authorization Layer"]
        Services[Application services]
        RBAC[RBAC and session engine]
        Crypto[Bcrypt and Fernet crypto]
        Audit[HMAC audit logger]
        Services -->|JWT and permission checks| RBAC
        Services -->|encrypt/decrypt fields| Crypto
        Services -->|record security events| Audit
    end

    subgraph TB3["Trust Boundary 3: Secret Configuration"]
        Env[".env / Process Environment<br/>(JWT_SECRET, AUDIT_KEY, FERNET_KEY)"]
    end

    subgraph TB4["Trust Boundary 4: Persistence & Backup Storage"]
        SQLite[(SQLite database + append-only triggers)]
        Recovery[CLI backup and restore]
        Recovery -->|integrity and chain check| SQLite
    end

    Admin[Administrator CLI] -->|backup / restore / verify-chain| Recovery
    Flet -->|validated service calls| Services
    Env -.->|runtime keys only| RBAC
    Env -.->|runtime keys only| Crypto
    Env -.->|runtime keys only| Audit
    RBAC -->|live user & role lookup| SQLite
    Services -->|parameterized SQL| SQLite
    Audit -->|append-only INSERT| SQLite