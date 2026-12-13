# Qwist LMS

Qwist LMS is a Python 3.12/Flet educational application that lets four
fictional roles create, approve, play, administer, and audit learning courses
through server-side RBAC. This project is a Track B1 implementation and extends
the application development work with authentication, identity management,
encrypted fields, a tamper-evident audit trail, security testing, and recovery.

It supports SDG 4 (Quality Education) through simulated learning content and
SDG 16 (Peace, Justice and Strong Institutions) through accountable and
auditable access controls.

## Roles

| Role | Allowed actions |
|---|---|
| Student | Read and play published courses |
| Teacher | Create and manage owned draft courses and questions; cannot approve |
| Admin | Manage users and roles, manage course content, approve drafts, and audit |
| Auditor | Read course metadata, users, and audit events; verify the audit chain |

The authoritative role-permission data is in `data/schema.sql`. UI hiding is
not authorization: protected operations call `app/rbac.py` and reject missing
permissions in the service layer.

## Security overview

- Bcrypt password hashes and a generic login failure message
- Configurable login lockout and inactive-account rejection
- Short-lived signed HS256 JWT sessions with logout revocation
- Live role and permission checks after role or account changes
- Central, deny-by-default permission enforcement
- Owner checks and author-versus-approver separation of duties
- HMAC-SHA256 audit chain and append-only audit triggers
- Fernet-encrypted email and course internal-note fields
- Secrets loaded from environment variables
- Parameterized SQLite queries

## Project structure

```text
app/       application entry point, services, views, RBAC, crypto, and audit
data/      SQLite schema and fictional demo seed
tests/     SQLite authorization and Flet frontend tests
security/  Bandit and pip-audit reports
docs/      CS 319 IAS documents
.github/   GitHub Actions CI and security workflows
```

## Requirements

- Python 3.12 or newer
- SQLite 3
- Windows, Linux, or macOS

Packages are pinned in `requirements.txt`.

## Local setup

Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python -m app.cli initdb
python -m app.cli seed
python main.py
```

Linux or macOS:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
cp .env.example .env
python -m app.cli initdb
python -m app.cli seed
python main.py
```

Edit `.env` only with locally generated secrets. Never commit `.env`.
Generate independent values with:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

`QWIST_DB` may point to a dedicated test or demo database. The default
database is `data/qwist.db`.

## Demo accounts

The seed script creates fictional names only. Usernames are:

| Username | Role |
|---|---|
| `admin.lira` | Admin |
| `teacher.ana` | Teacher |
| `teacher.ben` | Teacher |
| `student.cy` | Student |
| `auditor.dana` | Auditor |

Seed passwords are read from the five per-user environment variables listed
in `.env.example`. Before running the seed command, replace each placeholder
in your local `.env` with a unique password that meets the configured policy.
The seed script rejects placeholder values and does not print passwords.

Reset bundled demo accounts and courses with:

```bash
python -m app.cli seed --force
```

## Tests and security checks

Install the development tools before running tests and scans:

```bash
python -m pip install -r requirements-dev.txt
```

```bash
python -m pytest -v
python -m bandit -r . -x ./.venv -f txt -o security/bandit_report.txt
python -m pip_audit -r requirements.txt -f text -o security/pip_audit.txt
python -m app.cli verify-chain
```

Bandit also has a repository workflow. CI installs pinned dependencies and
runs Bandit, pip-audit, and pytest on pull requests and pushes to `main`.

## Backup and restore

```bash
python -m app.cli backup backups/qwist-backup.db
python -m app.cli restore backups/qwist-backup.db
```

Backups and restores are refused if SQLite integrity fails or the audit chain
is broken. The live database and backup directory are not included in Git.

## Known limitations

- This Flet desktop prototype uses SQLite and is not a production identity system.
- A desktop app does not automatically provide OWASP ZAP HTTP traffic; PT cases
  are also tested through service-layer calls.
- Peer penetration testing and the final recorded demonstration must be added
  to the evidence before the December 10, 2026 submission.
- The audit log is tamper-evident, but external signed audit archival and
  centralized monitoring are not implemented.

## Sources and acknowledgments

- Python, Flet, Bcrypt, PyJWT, and Cryptography official documentation
- OWASP Top 10 and OWASP authentication, access control, and logging guidance
- National Privacy Commission guidance for Data Privacy Act breach notification
- SQLite documentation for transactions, integrity checks, and backup
- CS 319 course lessons on CIA, RBAC, audit chains, risk, and continuity

The team used these sources to select framework features and security controls;
implementation decisions and test cases were written and verified by the team.

## Recorded demo

The final IAS recording link will be added here as an Unlisted YouTube URL
after the exact submitted ZIP is recorded. A README-only commit may then add
the link as required by the assignment.