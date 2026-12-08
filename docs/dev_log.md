# Development Log — Qwist (Secure Access Control System Prototype)

## Milestone 1 (Week 12): Scenario, Track Declaration & Repository Setup

### Entry 1 — 2026-11-25 (written by: Jaressen Kyle Salcedo)
* **Built:** Initialized the `qwist` Git repository (`f137431`), added the project `LICENSE`, and configured `.gitignore`.
* **Problem:** Standard Python `.gitignore` templates do not exclude local SQLite database files (`*.db`, `*.sqlite3`) or environment secret files (`.env`), risking accidental commits of sensitive keys or test databases.
* **Fix:** Added explicit rules in `.gitignore` (`f137431`) to block `.env`, virtual environments (`.venv/`), `__pycache__/`, and local database artifacts before any application code was pushed.
* **Security decision:** Established repository hygiene and secret-exclusion rules from the initial commit so cryptographic keys (`JWT_SECRET`, `AUDIT_KEY`, `FERNET_KEY`) can never enter Git history.
* **Learned:** Configuring `.gitignore` before creating application modules prevents accidental secret leaks across all team branches.
* **Next:** Define initial package dependencies in `requirements.txt` and build the base Flet game and management views.

### Entry 2 — 2026-12-02 (written by: Jaressen Kyle Salcedo)
* **Built:** Added `requirements.txt` (`fb5c079`) with initial project dependencies and updated the `LICENSE` copyright holder (`e5c079c`, `35187db`).
* **Problem:** Unpinned or missing dependency specifications caused inconsistent local environments across team members' machines when setting up Python virtual environments.
* **Fix:** Created `requirements.txt` (`fb5c079`) to standardize required libraries across the team's `venv` setups.
* **Security decision:** Standardized dependency tracking early so third-party packages can be audited with `pip-audit` and pinned to known-safe versions.
* **Learned:** Reproducible builds start with a shared `requirements.txt` before feature branches diverge.
* **Next:** Upload the base Flet UI and game prototype and begin structuring the role views.

### Entry 3 — 2026-12-02 (written by: Chris Jericho Francisco)
* **Built:** Uploaded the base Flet application (`ecc3767`), including `main.py`, the tunnel-runner game loop (`views/game_view.py`), creator studio (`views/studio_view.py`), teacher dashboard (`views/teacher_view.py`), and initial `views/rbac_view.py` and `views/audit_view.py` interfaces, using temporary JSON state persistence (`store.py`, `pathrunner_state.json`).
* **Problem:** While building the base prototype, storing quiz state and user sessions in plain JSON files (`store.py`, `pathrunner_state.json`) meant there was no server-side enforcement or database-backed role checking—anyone with access to the local JSON file could inspect answers or alter scores.
* **Fix:** Built the initial RBAC and audit view scaffolds (`views/rbac_view.py`, `views/audit_view.py`) to separate interface navigation by role, preparing the views to connect to a dedicated SQLite security backend.
* **Security decision:** Treated `store.py` and `pathrunner_state.json` strictly as temporary UI prototyping scaffolding, planning a full migration to server-side SQLite RBAC tables so the UI never holds authorization authority.
* **Learned:** Prototyping the Flet game loop and views first clarified which exact actions (quiz creation, approval, gameplay scoring, and log viewing) require service-layer permission guards.
* **Next:** Replace insecure `random` usage in `game_view.py` and reorganize the views into the required `app/` directory structure.

---

## Milestone 2 (Week 14): Directory Standardization, CI Pipeline & Game Hardening

### Entry 4 — 2026-12-03 (written by: Kurt Rainier Aquino)
* **Built:** Set up the GitHub Actions CI security pipeline (`.github/workflows/ci.yml`, `6cd67e3`), migrated UI modules into `app/views/` (`ea0bedd`), removed duplicate root `views/` files (`688e28e`), and initialized `tests/test_authz_matrix.py`.
* **Problem:** Moving view files from root `views/` into `app/views/` left duplicate modules and broke guest/unauthenticated state handling in `audit_view.py` and `rbac_view.py`.
* **Fix:** Deleted the stale root `views/audit_view.py` and `views/rbac_view.py` files (`688e28e`), updated imports in `main.py`, and adjusted `app/views/audit_view.py` and `app/views/rbac_view.py` to handle guest users safely with clear feedback.
* **Security decision:** Enabled automated `bandit`, `pip-audit`, and `pytest` checks in `.github/workflows/ci.yml` (`6cd67e3`) so static analysis and authorization tests run automatically on every pull request.
* **Learned:** Enforcing the required directory structure (`app/`, `data/`, `tests/`, `security/`, `docs/`) early prevents import mismatches between local runs and CI pipelines.
* **Next:** Harden tunnel randomization in `game_view.py` and add structured audit event logging to gameplay interactions.

### Entry 5 — 2026-12-03 (written by: Chris Jericho Francisco)
* **Built:** Hardened tunnel/question selection in `views/game_view.py` (`ed91329`) and implemented tunnel locking, digging, and path-tracking mechanics (`957a079`, `b65750b`) alongside `lastScore` fixes (`c4c58b6`).
* **Problem:** Question/tunnel randomization used Python's standard `random` module, which is deterministic/predictable and flagged by `bandit` (B311), and rapid tunnel collisions caused `lastScore` values to desynchronize in `store.py`.
* **Fix:** Replaced `random` with Python's cryptographically secure `secrets` module (`ed91329`) and corrected `lastScore` state updates and audit event formatting (`c4c58b6`).
* **Security decision:** Used `secrets` instead of `random` so quiz tunnel placement cannot be predicted via PRNG seed attacks, and routed tunnel lock events into the audit log structure.
* **Learned:** Static analysis tools like `bandit` catch subtle weaknesses even inside game-loop logic that impacts assessment fairness.
* **Next:** Enhance HUD controls and error handling during active gameplay.

---

## Milestone 3 (Week 16): Backend Security Core, CI Scanners & Gate Check 2 (G1–G8)

### Entry 6 — 2026-12-07 (written by: Jaressen Kyle Salcedo)
* **Built:** Implemented the full SQLite database schema (`data/schema.sql`) and server-side security core (`ebf2b77`): `bcrypt` password hashing (`app/security/passwords.py`), login lockout and `PyJWT` tokens (`app/security/tokens.py`, `app/services/auth.py`), `Fernet` field encryption (`app/security/crypto.py`), HMAC-SHA256 chained audit logging (`app/security/audit.py`), central deny-by-default RBAC (`app/rbac.py`), and backup/restore services (`app/services/backup.py`), removing the legacy `pathrunner_state.json` dependency.
* **Problem:** During initial testing of `app/cli.py` and `data/seed_demo.py`, generated demo user passwords were printed directly to standard output, risking credential exposure in logs and screen recordings.
* **Fix:** Removed plaintext password display from `app/cli.py` and `data/seed_demo.py` (`a8bf6d0`) and configured `.env.example` so all secrets (`JWT_SECRET`, `AUDIT_KEY`, `FERNET_KEY`) are loaded strictly from environment variables.
* **Security decision:** Stored only `sub` (user ID) and short `exp` claims inside `PyJWT` tokens (rejecting the `none` algorithm) while querying `users.active = 1` and role permissions fresh from SQLite on every service call so deactivated users lose access immediately.
* **Learned:** Separating identity (`sub` in JWT) from authorization (live database RBAC lookup) prevents stale-token privilege escalation after role changes or deactivation.
* **Next:** Expand CI security workflows and build out the SQLite-backed `pytest` authorization matrix.

### Entry 7 — 2026-12-07 (written by: Kurt Rainier Aquino)
* **Built:** Added dedicated `bandit` (`5a9397f`) and `CodeQL` (`a2697e0`) GitHub Actions workflows and expanded `tests/test_authz_matrix.py` and `tests/test_frontend.py` (`da08101`).
* **Problem:** Running `pytest` directly in GitHub Actions failed with import resolution errors (`ModuleNotFoundError`) when resolving `app` packages across test files.
* **Fix:** Updated `.github/workflows/ci.yml` to invoke `python -m pytest` (`2d439d2`, `b9587a3`) and removed error-masking shell flags (`da74dfb`) so failing security tests fail the CI job cleanly.
* **Security decision:** Added negative test cases in `tests/test_authz_matrix.py` covering every role-permission pair, deactivated accounts, invalid tokens, and unauthorized resource modifications.
* **Learned:** Running `python -m pytest` ensures consistent Python path resolution across local virtual environments and CI containers.
* **Next:** Refactor the authorization matrix for full SQLite-backed validation and verify the refactored Flet UI integration.

---

## Milestone 4 (Week 17): UI Integration, Pentest Fixes & Final Submission Prep

### Entry 8 — 2026-12-08 (written by: Chris Jericho Francisco)
* **Built:** Completed the `refactor/new_ui` overhaul (`b48dbca`, `f560d64`, `0dabd50`), adding `app/views/users_view.py`, removing legacy `store.py`, refactoring `data/seed_demo.py` with a `--force` option, and refining role-aware controls in `menu_view.py` and `studio_view.py`.
* **Problem:** Retaining the session token inside client-side `app_state` complicated disconnect cleanup and risked leaving active tokens in memory when switching users or closing the Flet window.
* **Fix:** Removed token storage from `app_state` (`f560d64`), simplified `on_disconnect` cleanup in `main.py`, and updated `menu_view.py` and `studio_view.py` (`0dabd50`) to reflect role permissions cleanly.
* **Security decision:** Kept UI role checks strictly for display convenience while relying on the backend service layer (`app/rbac.py`, `app/services/`) to enforce permissions, ownership rules, and last-admin protections.
* **Learned:** Removing client-side state files (`store.py`) and token caching simplifies session invalidation and prevents UI-level authorization drift.
* **Next:** Finalize dependency pins and run final penetration test and submission checks.

### Entry 9 — 2026-12-08 (written by: Kurt Rainier Aquino)
* **Built:** Split dev/test tools into `requirements-dev.txt` (`6647892`, `1b8aceb`), updated `tests/test_authz_matrix.py` for full SQLite-backed RBAC validation (`9e0b793`, `24f6b32`), fixed `safe_update` error handling in `app/views/studio_view.py` (`d1535f4`), and finalized the eight IAS documents (`3548822`, `deecbae`).
* **Problem:** `studio_view.py` raised an unhandled `RuntimeError` when updating detached UI controls during fast view changes, and dependency updates in `requirements.txt` required version alignment for clean `pip-audit` checks.
* **Fix:** Wrapped UI control updates in `safe_update` (`d1535f4`) to handle `RuntimeError` safely without exposing tracebacks, and pinned `cryptography==43.0.1` in `requirements.txt` (`b429933`).
* **Security decision:** Enforced fail-closed error handling across both the UI and service layers so runtime exceptions never leak internal file paths, SQLite table names, or stack traces to end users.
* **Learned:** Isolating runtime dependencies (`requirements.txt`) from testing/linting packages (`requirements-dev.txt`) reduces supply-chain exposure and keeps `pip-audit` reports focused on production code.
* **Next:** Verify user deletion permissions (`d868f4a`) and package `ias_<teamname>_qwist.zip` for the recorded demo.

### Entry 10 — 2026-12-08 (written by: Chris Jericho Francisco)
* **Built:** Completed the full UI overhaul (`8f14684`, `86534a1`, `de1bed7`), adding dedicated password-change views (`app/views/change_password_view.py`), device orientation helpers (`app/utils/orientation.py`), redesigned user management (`app/views/users_view.py`), and updated frontend interaction tests (`tests/test_frontend.py`).
* **Problem:** During rapid navigation and layout updates in `login_view.py` and `change_password_view.py`, detached Flet controls threw `RuntimeError` exceptions, and session state handling during password changes needed tighter cleanup.
* **Fix:** Added defensive `RuntimeError` guards in `app/views/login_view.py` (`7ddbb5d`), streamlined session state transitions in `app/views/change_password_view.py` (`9119b67`), and expanded `tests/test_frontend.py` (`de1bed7`) to verify role-based UI visibility and controls.
* **Security decision:** Separated password-change flows into a dedicated view backed by service-layer re-authentication (`app/services/auth.py`) and removed temporary layout probe scripts (`_users_layout_probe.py`) from production paths.
* **Learned:** Validating UI control lifecycle states alongside frontend authorization tests prevents unhandled exceptions from surfacing during live demonstrations.
* **Next:** Finalize user deletion endpoints and Android/desktop storage configuration.

### Entry 11 — 2026-12-08 (written by: Jaressen Kyle Salcedo)
* **Built:** Added user deletion services and corresponding RBAC permissions (`d868f4a` across `app/services/identity.py`, `app/api.py`, `data/schema.sql`, and `tests/test_authz_matrix.py`), configured Android-compatible release requirements (`cf63b7e`, `d1442ad`), and implemented Flet storage path resolution and local secret fallback generation in `app/config.py` (`bbd7d72`).
* **Problem:** When running the packaged Flet application from a freshly unzipped directory without pre-populated environment variables or custom storage paths, database resolution and startup secret loading could fail across desktop and mobile environments.
* **Fix:** Updated `app/config.py` (`bbd7d72`) to resolve Flet's application storage path reliably for the SQLite database and generate local fallback keys when environment variables are absent, while keeping `.env.example` documented for explicit configuration.
* **Security decision:** Protected the new user deletion permission in `app/services/identity.py` (`d868f4a`) with central `@require` RBAC enforcement, audit logging, and last-administrator safeguards so the final admin account can never be deleted.
* **Learned:** Handling platform-specific storage paths in `app/config.py` ensures the application runs cleanly from any unzipped folder on any machine without hardcoded paths.
* **Next:** Remove temporary probe/placeholder files (`_users_layout_probe.py`, `docs/placeholder.doc`) and verify the final submission zip.