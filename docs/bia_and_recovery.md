# Business Impact Analysis and Recovery

## Critical functions

| Function | Maximum tolerable downtime | RTO | RPO | Recovery priority |
|---|---:|---:|---:|---|
| Authentication and session validation | 4 hours | 2 hours | 15 minutes | P1 |
| Course and question access | 8 hours | 4 hours | 1 hour | P2 |
| Audit verification | 4 hours | 2 hours | 15 minutes | P1 |

## Impact assumptions

SQLite is the local database used by the prototype. A fictional outage would
block learning, identity administration, or accountability. Backup and restore
must preserve referential integrity and the HMAC audit chain.

## Backup method

`app/services/backup.py` opens the source SQLite database, checkpoints WAL,
uses SQLite's backup API, verifies `PRAGMA integrity_check`, and verifies the
audit chain before certifying a backup. Successful backup files receive mode
`0600` when the host allows it.

The production-like CLI commands are:

```bash
python -m app.cli backup backups/pathrunner-backup.db
python -m app.cli restore backups/pathrunner-backup.db
```

## Restore test evidence

The restore test is required before submission. Record:

1. Live database row counts and SHA-256 hash.
2. The backup command and JSON result.
3. The audit-chain verification result.
4. Restore to a separate test database or temporary destination.
5. Restored row counts and SHA-256 hash.
6. Whether counts and chain status match.

Recommended commands:

```powershell
Get-FileHash data\pathrunner.db -Algorithm SHA256
python -m app.cli backup backups\restore-test.db
python -m app.cli restore backups\restore-test.db --destination data\restored-test.db
Get-FileHash data\restored-test.db -Algorithm SHA256
python -m app.cli verify-chain
```

Measured restore results are recorded below.

## Measured restore evidence

Executed on 2026-12-13 with Python 3.12.7 using a temporary SQLite database
seeded only with the project's fictional demo data. The backup was restored to
a separate temporary destination; neither file was the normal application
database.

| Table | Before | Restored |
|---|---:|---:|
| `roles` | 4 | 4 |
| `permissions` | 21 | 21 |
| `role_permissions` | 38 | 38 |
| `users` | 5 | 5 |
| `user_roles` | 5 | 5 |
| `courses` | 4 | 4 |
| `questions` | 5 | 5 |
| `revoked_tokens` | 0 | 0 |
| `audit_events` | 1 | 1 |

- Backup result: `ok: true`, integrity `ok`, 131072 bytes.
- Restore result: `ok: true`, integrity `ok`.
- Logical row-data SHA-256 before and after: `a8ecab42fe775005521369ca7aeb7eb8307b0e6be3390b96a1a3a4bb4d2db7e1` (matching).
- Audit-chain verification: `ok: true`, 1 entry, both before and after.
- Overall: row counts and logical-data hash matched; the restored audit chain verified.

The logical-data hash was calculated from the ordered rows of every non-system
table; it is not a hash of the SQLite database file itself.
