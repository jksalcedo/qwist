# Development Log

Entries are written from the team's dated Git and test history. Every entry
records what changed, the problem, diagnosis/fix, security decision, and next
step.

## 2026-12-07, Entry 1 (written by: Kurt Rainier Aquino)

**Built or decided:** Added SQLite-backed authorization matrix coverage for
role permissions, lockout, deactivation, course ownership, separation of duties,
and audit tampering.

**Problem:** The original frontend-oriented tests used legacy APIs and did not
exercise the actual SQLite services.

**Fix:** Replaced obsolete assumptions with real database rows and service calls.

**Security decision:** Tests should validate the central service and database
state, not only UI rendering.

**Learned and next:** Negative cases are essential; the next step is stale-token
and expired-token coverage.

## 2026-12-08, Entry 2 (written by: Kurt Rainier Aquino)

**Built or decided:** Refactored frontend tests to build and exercise the current
Flet login, menu, Studio, Teacher, audit, RBAC, and game views.

**Problem:** The current UI uses `Username` and `Password`, a database session,
and a `Stack` game root rather than the legacy JSON-store controls.

**Fix:** Updated control discovery and created isolated temporary SQLite databases.

**Security decision:** Frontend tests must not use real local data or persist
outside temporary test files.

**Learned and next:** Keep frontend tests independent of production databases.

## 2026-12-08, Entry 3 (written by: Kurt Rainier Aquino)

**Built or decided:** Added pytest and fixed GitHub Actions to install dependencies
with `python -m pip`.

**Problem:** GitHub Actions reported `No module named pytest`.

**Fix:** Added pytest to `requirements.txt` and installed the manifest with the
same Python interpreter used by tests.

**Security decision:** CI should never accept "no tests collected" as success.

**Learned and next:** Remove version conflicts and verify every CI run.

## 2026-12-08, Entry 4 (written by: Kurt Rainier Aquino)

**Built or decided:** Added least-privilege workflow permissions in CI.

**Problem:** CodeQL reported that workflow permissions were not declared.

**Fix:** Set workflow-level `permissions: contents: read`.

**Security decision:** CI receives only repository-read access unless a later job
requires a documented exception.

**Learned and next:** Keep permission scope least-privilege.

## 2026-12-08, Entry 5 (written by: hesuchris2)

**Built or decided:** Refactored the Flet UI and role handling in menu and Studio
views and updated demo seeding.

**Problem:** UI and role behavior needed to match the new database-backed session
model and course workflow.

**Fix:** Updated view data flow and seed behavior, preserving fictional demo data.

**Security decision:** Role state must come from resolved database sessions.

**Learned and next:** Verify role changes with direct service tests.

## 2026-12-08, Entry 6 (written by: Kurt Rainier Aquino)

**Built or decided:** Ran the complete pytest suite and fixed a Studio control
mount issue found by frontend tests.

**Problem:** Flet raised `RuntimeError: Control must be added to the page first`
when `safe_update` read `.page` on an unattached control.

**Fix:** Guarded the update with a `RuntimeError` exception when the control is
not mounted.

**Security decision:** Test isolation exposed real UI behavior, but UI guards
do not replace service authorization.

**Learned and next:** Continue direct authorization testing.

## 2026-12-08, Entry 7 (written by: Kurt Rainier Aquino)

**Built or decided:** Added a draft IAS documentation set and traceability to
the existing implementation.

**Problem:** The repository had no complete set of required IAS documents.

**Fix:** Created the gate, design, risk, policy, recovery, test, log, and
contribution documents.

**Security decision:** Draft documents distinguish verified evidence from work
that still requires screenshots or peer testing.

**Learned and next:** Execute PT01-PT10 and peer retesting.

## 2026-12-08, Entry 8 (written by: Kurt Rainier Aquino)

**Built or decided:** Prepared final submission cleanup and README instructions.

**Problem:** The repository has merge-state, packaging, and secret/junk risks.

**Fix:** Documented setup and submission requirements; pending team actions are
to resolve the merge, clean generated files, run a fresh test suite, and create
the IAS ZIP.

**Security decision:** The exact submitted commit must be unambiguously tested
and marked `ias-final` if the repository is shared.

**Learned and next:** Record the demo from the unzipped final submission.

## 2026-12-08, Entry 9 (written by: Jaressen Kyle Salcedo)

**Built or decided:** Implemented the database-backed security core: bcrypt
password hashing, login lockout and signed JWT sessions, Fernet field
encryption, HMAC-SHA256 audit chaining, central RBAC, the service layer, the
SQLite schema, and the public API facade.

**Problem:** The legacy Flet app kept users and passwords in a local JSON file
and enforced roles with a hard-coded dictionary, so passwords were recoverable
and authorization did not follow the database.

**Fix:** Replaced the legacy path with `data/schema.sql`, `app/db.py`,
`app/rbac.py`, `app/security/*`, `app/services/*`, and `app/api.py`; the views
now resolve database sessions and call the services.

**Security decision:** Authorization is deny-by-default in the service layer,
roles and permissions are loaded from SQLite on every request, sensitive
identity actions require password re-entry, and confidential fields are
encrypted at rest.

**Learned and next:** Keep the security regression suite next to the SQLite
authorization tests so PT01-PT10 evidence stays reproducible.
