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
python -m app.cli backup backups/qwist-backup.db
python -m app.cli restore backups/qwist-backup.db
```

## Restore test evidence

### Isolated seeded-database run — 2026-12-14

This run used a temporary database initialized and seeded by the application.
It did not read or modify the configured local application database. The source
and restored database were separate files in a temporary directory.

Commands executed with `QWIST_DB` pointing to the temporary source database:

```powershell
python -m app.cli backup <temporary-directory>\backup.db
python -m app.cli restore <temporary-directory>\backup.db --destination <temporary-directory>\restored.db
```

| Table | Source rows | Restored rows |
|---|---:|---:|
| `audit_events` | 4 | 4 |
| `courses` | 4 | 4 |
| `permissions` | 22 | 22 |
| `questions` | 5 | 5 |
| `revoked_tokens` | 0 | 0 |
| `role_permissions` | 39 | 39 |
| `roles` | 4 | 4 |
| `user_roles` | 5 | 5 |
| `users` | 5 | 5 |

- Backup CLI: exit code 0; `ok: true`; 131,072 bytes; integrity `ok`;
  audit-chain entries: 4.
- Restore CLI: exit code 0; `ok: true`; integrity `ok`; audit-chain entries: 4.
- `PRAGMA integrity_check`: `ok` for source and restored databases.
- `verify_chain`: `ok: true` for source and restored databases.
- Canonical logical-data SHA-256 matched before and after restore:
  `dfb076a1e4de6db06dee53a1b07d5b465e6b96d810734eded0849af3e6c08fb0`.
- Backup and restored-file SHA-256 matched:
  `c775158ae4153a5a10703c3b4a6627f5cba2009e6c75f41aa5617a51cf122596`.
  The source file's raw SHA-256 differed, while its row counts and canonical
  logical-data hash matched the restored database.

This verifies the CLI backup/restore path with representative seeded data.
Repeat against an authorized copy of the configured local database if the
submission requires evidence from that specific database.
