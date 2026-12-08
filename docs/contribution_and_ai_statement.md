# Contribution and AI Statement

## Team contributions

This is a draft statement; list every team member and confirm commit evidence
before final submission.

| Member | Primary work | Git evidence |
|---|---|---|
| Kurt Rainier Aquino | Backend and SQLite RBAC work, authorization tests, frontend test refactor, CI fixes, Bandit and documentation support | Repository commits on `main` and `refactor/new_ui`, including test, pytest, CI-permission, and merge commits |
| Jared Chris (`hesuchris2`) | Flet UI refactor, role handling, demo seeding, and branch integration | Commits under `hesuchris2` in the recent Git history |
| Team member 3, if applicable | Complete and add specific code, test, security, or documentation work | Add GitHub username and commit links |

Every member must verify that the work in this table matches the final Git
history and is able to explain it on camera.

## AI use declaration

AI tools were used in this session for:

- Reviewing the rubric and identifying missing deliverables
- Refactoring test structure
- Fixing CI dependency installation and test commands
- Applying Bandit-safe test patterns
- Drafting and organizing documentation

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
