# RBAC Gate Check

This table is the evidence map for gate items G1-G8.

| Gate | Implementation | Evidence |
|---|---|---|
| G1 Password storage | Bcrypt password hashes in `app/security/passwords.py`; password validation in `app/validation.py`; per-user seed passwords are read from environment variables and policy-validated in `data/seed_demo.py` | Seven passing tests in `tests/test_seed_demo.py` cover missing, placeholder, and invalid values, valid hashes, skip behavior, forced reseeding, and CLI output secrecy; `test_login_failures_are_generic_and_lock_the_account`; pip-audit found no known dependency vulnerabilities |
| G2 Login handling | Same `AuthenticationError` for missing and wrong credentials; lockout settings and inactive-user rejection in `app/services/auth.py` | Generic failure and five-attempt lockout tested by `test_login_failures_are_generic_and_lock_the_account` and `test_pt02_brute_force_lockout_and_generic_error`; inactive-account login and failed-login audit evidence still need tests |
| G3 Session or token | HS256 JWT expiry, issuer, JTI and token version in `app/security/tokens.py`; logout revocation and deactivation checks in `app/services/auth.py` | `test_g3_pt06_pt07_token_tampering_logout_and_revocation` covers logout, deactivation, expiry, signature tampering, and `alg=none`; role-change freshness remains untested |
| G4 Roles and permissions as data | Four roles and 21 permissions in `data/schema.sql` plus role-permission join tables | Permission matrix in `security_design.md`; `test_full_role_permission_matrix` |
| G5 Server-side enforcement | `rbac.require_permission()` and deny-by-default `rbac.has_permission()` queried by service operations | `test_full_role_permission_matrix` and `test_pt03_pt04_pt05_access_control_attacks` cover matrix enforcement, ownership denials, direct role denial, and unauthenticated access |
| G6 Administration safeguards | Identity lifecycle in `app/services/identity.py`, with actor reauthentication, last-admin protection, and no self role escalation | `test_g6_admin_safeguards_no_self_escalation_or_self_role_change` covers non-admin role-assignment denial and self-role-change denial; reauthentication, last-admin, and role grant/revoke/reactivation evidence remain incomplete |
| G7 Audit trail | Login, denial, role, course and identity events in `app/security/audit.py`; HMAC chain and append-only triggers | `test_g7_pt09_audit_completeness_and_tamper_detection` checks secret omission, Auditor write denial, and tamper detection after bypassing the update trigger; normal trigger enforcement and deletion cases remain untested |
| G8 Authorization tests | SQLite role-permission matrix in `tests/test_authz_matrix.py` and frontend tests in `tests/test_frontend.py` | On 2026-12-14, full suite passed 30 tests and 99 subtests with `python -m pytest -q` |

## Current verification status

On 2026-12-14, `python -m pytest -q` passed **30 tests and 99 subtests** in the
local project environment. On the same date, Bandit reported no issues in
9,930 lines across `app/`, `data/`, and `main.py`, and pip-audit reported no
known vulnerabilities in `requirements.txt`. Final evidence must be rerun from
the exact submitted ZIP and retained with the submission.
