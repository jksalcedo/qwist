# Contribution and AI Statement

## 1. Team Contributions & Git Evidence

| Member Name (GitHub Handle) | Assigned Role | Primary Modules & Deliverables | Git Commit / PR Evidence |
| :--- | :--- | :--- | :--- |
| **Chris Jericho Francisco (`hesuchris2`)** | **RBAC & Game Service Lead** | Flet UI refactor (`app/views/`), game loop & tunnel mechanics, role switching, demo seeding (`data/seed_demo.py`), and branch integration (`refactor/new_ui`) | Commits by `hesuchris2` on `refactor/new_ui` and `main` *(replace with exact 7-char commit hashes / PR #s before final zip)* |
| **Kurt Rainier Aquino (`krztt`)** | **QA & DevOps Lead** | SQLite schema & DB integration, automated `pytest` / `unittest` authorization matrix (`tests/`), GitHub Actions CI security pipeline (`.github/workflows/ci.yml`), `bandit` & `pip-audit` compliance, and security documentation (`docs/`) | Commits on `main` and `refactor/new_ui` for `pytest`, CI pipeline, Bandit fixes, and PR merges *(replace with exact 7-char commit hashes / PR #s before final zip)* |
| **Jaressen Kyle Salcedo (`jksalcedo`)** | **Auth & Crypto Lead** | Password hashing (`bcrypt`), login lockout & session tokens (`PyJWT`), field encryption (`Fernet`), and HMAC-chained audit logging (`app/auth.py`, `app/crypto.py`, `app/audit.py`) | *(Add exact 7-char commit hashes / PR #s from `git log` before final zip)* |

*Every member has verified that the work listed in this table matches the final Git commit history and can explain every line of their assigned modules during the Week 18 video demonstration.*

---

## 2. Declaration of AI Tool Usage

AI tools were used during development strictly as an assistant for:
* Reviewing the project rubric and identifying missing deliverables across `docs/` and `security/`.
* Refactoring test structure into `unittest.TestCase` patterns to avoid raw `assert` warnings in static analysis.
* Troubleshooting GitHub Actions CI dependency installation and `pytest` exit codes.
* Drafting and organizing documentation templates (`README.md`, `rbac_gate_check.md`, and `contribution_and_ai_statement.md`).


All AI-suggested security code and core decisions must be independently
reviewed, tested, and understood by the team. Per course rules, AI may not
write or fix password handling, token handling, permission checks, ownership/
separation rules, audit-chain code, or encryption; AI may suggest test ideas
that the team writes and runs.

Before submission, the team must confirm that no AI-authored core security code
is presented as team-written and that every security module can be explained
from the development log and Git history.

## Record of sources

- User-provided CS 319 assignment instruction and rubric
- Python, Flet, Bcrypt, PyJWT, Cryptography, Pytest, Bandit, and pip-audit docs
- OWASP access control, authentication, injection, and logging guidance
- SQLite documentation
- Git and GitHub Actions documentation

## Final contribution check

Before submission, run and retain:

```bash
git log --format="%h %an <%ae> %ad %s" --date=short
git shortlog -sne --all
git status
git diff --stat
```

Use these results to correct unequal or missing contribution evidence.
