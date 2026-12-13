# RBAC Gate Check

This table is the evidence map for gate items G1-G8.

| Gate | Implementation | Evidence |
|---|---|---|
| G1 Password storage | Bcrypt password hashes in `app/security/passwords.py`; password validation in `app/validation.py`; per-user seed passwords are read from environment variables and policy-validated in `data/seed_demo.py` | Seven passing tests in `tests/test_seed_demo.py` cover missing, placeholder, and invalid values, valid hashes, skip behavior, forced reseeding, and CLI output secrecy; `test_login_failures_are_generic_and_lock_the_account`; pip-audit found no known dependency vulnerabilities |
| G2 Login handling | Same `AuthenticationError` for missing and wrong credentials; lockout settings and inactive-user rejection in `app/services/auth.py` | Generic failure and five-attempt lockout tested by `test_login_failures_are_generic_and_lock_the_account`; inactive-account login and failed-login audit evidence still need tests |
| G3 Session or token | HS256 JWT expiry, issuer, JTI and token version in `app/security/tokens.py`; logout revocation and deactivation checks in `app/services/auth.py` | `test_deactivation_immediately_revokes_active_access`; logout, expiry/tampering, and role-change freshness are not tested |
| G4 Roles and permissions as data | Four roles and 21 permissions in `data/schema.sql` plus role-permission join tables | Permission matrix in `security_design.md`; `test_full_role_permission_matrix` |
| G5 Server-side enforcement | `rbac.require_permission()` and deny-by-default `rbac.has_permission()` queried by service operations | Role matrix and ownership denial tests; add direct service-denial and unauthenticated-call evidence |
| G6 Administration safeguards | Identity lifecycle in `app/services/identity.py`, with actor reauthentication, last-admin protection, and no self role escalation | Implementation exists; tests for reauthentication, role grant/revoke/reactivation, and last-admin safeguards are still required |
| G7 Audit trail | Login, denial, role, course and identity events in `app/security/audit.py`; HMAC chain and append-only triggers | `test_audit_chain_detects_modified_event` detects bypassed row modification; normal trigger enforcement and audit-event coverage still need tests |
| G8 Authorization tests | SQLite role-permission matrix in `tests/test_authz_matrix.py` and frontend tests in `tests/test_frontend.py` | Run `python -m pytest -v` |

## Current verification status

On 2026-12-13, `python -m pytest -q` passed **16 tests and 92 subtests** in the
local project environment. Bandit reported no issues in `app/`, `data/`, and
`main.py`; pip-audit reported no known vulnerabilities. Final evidence must be
rerun from the exact submitted ZIP and retained with the submission.
