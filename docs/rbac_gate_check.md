# RBAC Gate Check

This table is the evidence map for gate items G1-G8.

| Gate | Implementation | Evidence |
|---|---|---|
| G1 Password storage | Bcrypt password hashes in `app/security/passwords.py`; password validation in `app/validation.py`; demo users use the seed script | `test_login_failures_are_generic_and_lock_the_account` and a `pip_audit`-clean dependency list |
| G2 Login handling | Same `AuthenticationError` for missing and wrong credentials; lockout settings and inactive-user rejection in `app/services/auth.py` | `test_login_failures_are_generic_and_lock_the_account`; inactive-login and failed-login audit cases still need explicit test evidence |
| G3 Session or token | HS256 JWT expiry, issuer, JTI and token version in `app/security/tokens.py`; logout revocation and deactivation checks in `app/services/auth.py` | `test_deactivation_immediately_revokes_active_access`; logout, expiry, token-tampering, and role-change freshness remain untested |
| G4 Roles and permissions as data | Four roles and 21 permissions in `data/schema.sql` plus role-permission join tables | Permission matrix in `security_design.md`; `test_full_role_permission_matrix` |
| G5 Server-side enforcement | `rbac.require_permission()` and deny-by-default `rbac.has_permission()` queried by service operations | Negative authorization tests and direct service calls |
| G6 Administration safeguards | Identity lifecycle in `app/services/identity.py`, with actor reauthentication, last-admin protection, and no self role escalation | Service safeguards are implemented; current suite needs focused admin lifecycle tests |
| G7 Audit trail | Login, denial, role, course and identity events in `app/security/audit.py`; HMAC chain and append-only triggers | `test_audit_chain_detects_modified_event`; login, denial, role-change, and append-only trigger evidence still needs broader tests |
| G8 Authorization tests | SQLite role-permission matrix in `tests/test_authz_matrix.py` and frontend tests in `tests/test_frontend.py` | Run `python -m pytest -v` |

## Current verification status

The repository virtual environment passed `python -m pytest -q` on 2026-12-11:
9 tests and 92 permission subtests passed. See the test report for the
remaining untested requirements. Repeat all checks against the exact submitted
ZIP before marking the final gate check complete.
