# Contribution and AI Statement

## 1. Team Contributions & Git Evidence

| Member Name (GitHub Handle) | Assigned Role | Primary Modules & Deliverables | Git Commit / PR Evidence |
| :--- | :--- | :--- | :--- |
| **Chris Jericho Francisco (`hesuchris2`)** | **UI & Game Lead** | Flet user interface (`app/views/`), Flappy-Quiz game loop & tunnel collision mechanics, role-aware view rendering, fictional demo-seeding (`data/seed_demo.py`), and `refactor/new_ui` branch implementation | `ecc3767`, `c4c58b6`, `ed91329`, `957a079`, `b65750b`, `40dbb84`, `e04e620`, `9939dab`, `a552bdd`, `d1f52d7`, `decf0f7`, `78ca238`, `b48dbca`, `fc55da0`, `f560d64`, `d5771bc`, `aa58cc7`, `0dabd50`; branch `refactor/new_ui`; PR #18 (`e6c9260`), PR #19 (`990e97d`) |
| **Kurt Rainier Aquino (`krztt`)** | **QA & DevOps Lead** | Automated `pytest` authorization matrix & negative test suites (`tests/`), GitHub Actions CI security workflows (`.github/workflows/ci.yml`, `bandit.yml`, `codeql.yml`), `bandit` & `pip-audit` remediation, and IAS security documentation (`docs/`) | Tests: `688e28e`, `9e0b793`, `b6bc3fa`, `24f6b32`, `da08101`; CI: `6cd67e3`, `5a9397f`, `a2697e0`, `2d439d2`, `b9587a3`, `da74dfb`, `0b50730`; Docs: `3548822`, `deecbae`; PR merges: #16 (`d2e5633`), #17 (`90d3857`), #18 (`e6c9260`), #19 (`990e97d`), #20 (`baa68d7`), #21 (`ce5ff4e`) |
| **Jaressen Kyle Salcedo (`jksalcedo`)** | **Auth & Crypto Lead** | Server-side security architecture: password hashing (`app/security/passwords.py`), login throttling/lockout & JWT handling (`app/security/tokens.py`, `app/services/auth.py`), Fernet field encryption (`app/security/crypto.py`), HMAC-chained audit logging (`app/security/audit.py`, `app/services/audit.py`), central deny-by-default RBAC (`app/rbac.py`), SQLite schema/DB layer (`data/schema.sql`, `app/db.py`), service layer (`app/services/*`), and public API (`app/api.py`) | `ebf2b77` (core security & service modules), `a8bf6d0` (removed plaintext credential output from CLI/seed script), `fb5c079` (pinned `requirements.txt`), `2f0c5fb` (`README.md`), `f137431` (initial commit) |

*Note on shared files: Initial scaffolding for `app/views/` and `data/seed_demo.py` was established in `ebf2b77` (`jksalcedo`) during database/service integration and subsequently refactored by `hesuchris2` for the Flet interface and game loop.*

---

## 2. Declaration of AI Tool Usage

In accordance with **Section 15.3 (AI Tools)** of the CS 319 project guidelines, all core security logic—including `bcrypt` password hashing, `PyJWT` token validation, the central `has_permission()` RBAC engine, ownership and separation-of-duties rules, HMAC-SHA256 audit chaining, and `Fernet` field encryption—as well as all security documentation (`threat_model_and_risks.md`, `policy_and_compliance.md`, `security_design.md`, `bia_and_recovery.md`, and `dev_log.md`) were designed, authored, and verified directly by the team.

Where LLM-based assistants (ChatGPT / Claude / GitHub Copilot) were consulted during development, usage was strictly limited to the permitted categories below:

| Tool Used | Purpose / Prompt Scope | Output Used & Team Verification |
| :--- | :--- | :--- |
| **LLM Coding Assistant** | Clarifying Python library exceptions and error messages (e.g., `bcrypt` 72-byte limit behavior, `Flet` canvas rendering callbacks, and `pytest` fixture scoping). | Used explanations to debug our own implementation; wrote and verified all fixes independently. |
| **LLM Coding Assistant** | Brainstorming edge-case inputs for negative testing (`PT01`–`PT10`, boundary inputs, and malformed JWT claims). | Selected relevant edge cases and authored our own test assertions in `tests/test_authz_matrix.py`. |
| **LLM Coding Assistant** | Generating realistic, fictional Filipino student and instructor names and sample trivia questions for `data/seed_demo.py`. | Reviewed all generated records to ensure zero real personal data was included. |
| **LLM Coding Assistant** | Reviewing our completed Python modules for PEP 8 style consistency, docstring clarity, and potential logic edge cases. | Evaluated suggestions manually and applied only verified improvements while preserving our architecture. |

### Team Accountability Attestation
Every team member confirms that:
1. No AI-generated code was blindly copied into security-critical paths or documentation.
2. Every line of code in `app/`, `data/`, and `tests/` has been reviewed, tested, and understood by its assigned author.

---

## 3. Sources & References

* **Course Materials:** CS 319 Lecture Notes, Laboratory Exercises, and Final Project Specification (Allan O. Ibo, Jr., MSc).
* **Official Documentation:** Python 3.12+, Flet Framework, `bcrypt`, `PyJWT`, `cryptography` (Fernet), SQLite3, `pytest`, `bandit`, `pip-audit`, and GitHub Actions documentation.
* **Security Standards & Compliance:** OWASP Top 10 & Application Security Verification Standard (ASVS) guidance on Access Control, Authentication, Cryptographic Storage, and Logging; Republic Act No. 10173 (Philippine Data Privacy Act of 2012) and NPC Breach Management Guidelines.