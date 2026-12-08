# IT Security Policy and Data Privacy Compliance

## 1. Access control

Only the minimum role permissions required for a task may be assigned.
Authorization is denied unless an active database role grants the requested
permission. Protected operations use the service layer and are never controlled
only by hidden UI elements.

## 2. Passwords and authentication

Passwords are adaptive-bcrypt hashes. They are never stored in plaintext.
Passwords must meet the configured length and character-class policy.
Unknown users and wrong passwords receive the same public error. Repeated
failures trigger the configured lockout. Deactivated users cannot authenticate.

## 3. Sessions

Sessions are short-lived signed JWTs. Tokens expire and logout revokes their JTI.
Role, permission, account status, and token version are rechecked from SQLite
on protected operations.

## 4. Data classification and handling

Public and internal course data is distinguished from confidential or restricted
identity and credential data. Email and course internal notes are encrypted.
Passwords, JWTs, and secret keys must never appear in logs or source control.
Logs contain actor, action, timestamp, outcome, reason, and redacted metadata.

## 5. Logging and incident response

The organization logs login success and failure, permission denials, role
changes, course changes, identity changes, and logout actions. Audit rows form
an HMAC chain and verify-chain is run after suspected deletion or alteration.

## Breach response procedure

1. Detect and record the suspected incident.
2. Contain the affected account, database, device, or service.
3. Preserve relevant audit, application, and backup evidence.
4. Notify the designated Data Protection Officer or project owner immediately.
5. Triage affected personal data and required remediation.
6. Notify the National Privacy Commission within 72 hours of discovery if the
   incident meets the notification threshold, and notify affected data subjects
   as required.
7. Eradicate the cause, rotate secrets and keys where appropriate, restore
   validated data, and document recovery.
8. Conduct a post-incident review and update controls and the risk register.

Timing must be based on actual facts and instructor guidance. The 72-hour
requirement is included because it is required in the course specification.

## Data Privacy Act mapping

| Principle or measure | System control | Evidence |
|---|---|---|
| Transparency | README, role table, policy and logged actions | Demo and documents |
| Legitimate purpose | Fictional education scenario and permission checks | Security design |
| Proportionality | Least privilege and restricted PII access | Role matrix |
| Data minimization | User, course and audit fields only for defined operations | Schema and serializers |
| Confidentiality | Fernet field encryption and masked PII | `app/security/crypto.py` |
| Integrity | HMAC audit chain and parameterized writes | Audit tests |
| Availability | Backup and restore with integrity/chain validation | BIA evidence |
| Accountability | Who/what/when/outcome audit entries | Audit chain |
| Organizational security | Password, session, RBAC, incident and recovery procedures | This policy |
