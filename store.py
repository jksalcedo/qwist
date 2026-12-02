import json
from datetime import datetime
from pathlib import Path

ROLE_PERMISSIONS = {
    "Student": ["quiz:play"],
    "Teacher": ["quiz:play", "quiz:create", "quiz:write"],
    "Admin": ["quiz:play", "quiz:create", "quiz:write", "quiz:approve", "audit:read"],
    "Auditor": ["quiz:play", "audit:read"],
}

ROLE_PALETTE = {
    "Student": {"dinoColor": "#10b981", "scarfColor": "#ef4444"},
    "Teacher": {"dinoColor": "#f59e0b", "scarfColor": "#2563eb"},
    "Admin": {"dinoColor": "#8b5cf6", "scarfColor": "#facc15"},
    "Auditor": {"dinoColor": "#06b6d4", "scarfColor": "#f97316"},
}

STATE_FILE = Path(__file__).resolve().parent / "pathrunner_state.json"


def get_default_state() -> dict:
    quizzes = [
        {
            "id": "quiz_rbac_101",
            "title": "RBAC Tunnels",
            "status": "PUBLISHED",
            "author": "system",
            "questions": [
                {
                    "prompt": "Which principle grants users only the minimum permissions needed?",
                    "tunnels": ["Least Privilege", "Open Access", "Root Sharing"],
                    "correct": 0,
                },
                {
                    "prompt": "In RBAC, permissions are assigned directly to what?",
                    "tunnels": ["IP Addresses", "Roles", "Browser Cookies", "Passwords"],
                    "correct": 1,
                },
                {
                    "prompt": "Who approves DRAFT courses before students can run them?",
                    "tunnels": ["Guest", "Student", "Admin"],
                    "correct": 2,
                },
            ],
        },
        {
            "id": "quiz_zerotrust_102",
            "title": "Zero-Trust Caverns",
            "status": "PUBLISHED",
            "author": "system",
            "questions": [
                {
                    "prompt": "What is the core motto of Zero-Trust Architecture?",
                    "tunnels": ["Trust Once", "Never Trust, Always Verify", "Perimeter Only"],
                    "correct": 1,
                },
                {
                    "prompt": "Which factor proves identity beyond just a password?",
                    "tunnels": ["MFA Token", "Public Wi-Fi", "Plaintext Hint", "Shared Login"],
                    "correct": 0,
                },
            ],
        },
    ]

    return {
        "currentUserId": None,
        "activeQuizId": "quiz_rbac_101",
        "activeFolderId": "quiz_rbac_101",
        "highScore": 0,
        "lastScore": 0,
        "users": [
            {
                "id": "u_student",
                "name": "Maya",
                "role": "Student",
                "password": "123",
                "dinoColor": "#10b981",
                "scarfColor": "#ef4444",
            },
            {
                "id": "u_teacher",
                "name": "Cruz",
                "role": "Teacher",
                "password": "123",
                "dinoColor": "#f59e0b",
                "scarfColor": "#2563eb",
            },
            {
                "id": "u_admin",
                "name": "Reyes",
                "role": "Admin",
                "password": "123",
                "dinoColor": "#8b5cf6",
                "scarfColor": "#facc15",
            },
            {
                "id": "u_auditor",
                "name": "Alex",
                "role": "Auditor",
                "password": "123",
                "dinoColor": "#06b6d4",
                "scarfColor": "#f97316",
            },
        ],
        "quizzes": quizzes,
        "folders": [
            {
                "id": q["id"],
                "title": q["title"],
                "status": q["status"],
                "questions": [
                    {
                        "id": f"q_{i}",
                        "prompt": item["prompt"],
                        "options": list(item["tunnels"]),
                        "tunnels": list(item["tunnels"]),
                        "correctIndex": item["correct"],
                        "correct": item["correct"],
                    }
                    for i, item in enumerate(q["questions"])
                ],
            }
            for q in quizzes
        ],
        "auditLog": [
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "actor": "system",
                "role": "Admin",
                "action": "SYSTEM_INIT",
                "target": "PathRunner LMS",
                "decision": "ALLOW",
                "reason": "Initialized default courses & RBAC roles",
            }
        ],
    }


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def load_state() -> dict:
    if not STATE_FILE.exists():
        fresh = get_default_state()
        save_state(fresh)
        return fresh
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or not isinstance(data.get("users"), list)
            or not isinstance(data.get("quizzes"), list)
        ):
            fresh = get_default_state()
            save_state(fresh)
            return fresh
        if not isinstance(data.get("auditLog"), list):
            data["auditLog"] = []
        if not isinstance(data.get("folders"), list):
            data["folders"] = []
        return data
    except Exception:
        fresh = get_default_state()
        save_state(fresh)
        return fresh


def reset_state() -> dict:
    fresh = get_default_state()
    save_state(fresh)
    return fresh


def get_current_user(state: dict) -> dict | None:
    if not state or not state.get("currentUserId"):
        return None
    for u in state.get("users", []):
        if u.get("id") == state["currentUserId"]:
            return u
    return None


def get_active_quiz(state: dict) -> dict:
    quizzes = state.get("quizzes") or get_default_state()["quizzes"]
    for q in quizzes:
        if q.get("id") == state.get("activeQuizId"):
            return q
    return quizzes[0]


def has_perm(state: dict, perm: str) -> bool:
    user = get_current_user(state)
    if not user:
        return False
    return perm in ROLE_PERMISSIONS.get(user.get("role", ""), [])


def record_audit(state: dict, action: str, target: str, decision: str, reason: str) -> None:
    user = get_current_user(state)
    logs = state.setdefault("auditLog", [])
    logs.insert(
        0,
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "actor": user["name"] if user else "Unknown",
            "role": user["role"] if user else "Guest",
            "action": action,
            "target": target,
            "decision": decision,
            "reason": reason,
        },
    )
    if len(logs) > 100:
        del logs[100:]
    save_state(state)


def create_account(state: dict, name: str, role: str, password: str, confirm_password: str) -> dict:
    clean_name = (name or "").strip()
    if not clean_name:
        return {"ok": False, "error": "Please enter a username."}
    if not role:
        return {"ok": False, "error": "Please select a role."}
    if not password:
        return {"ok": False, "error": "Please enter a password."}
    if password != confirm_password:
        return {"ok": False, "error": "Passwords do not match."}

    for u in state.get("users", []):
        if u["name"].lower() == clean_name.lower():
            return {"ok": False, "error": f'An account named "{clean_name}" already exists. Switch to Log In.'}

    colors = ROLE_PALETTE.get(role, {"dinoColor": "#10b981", "scarfColor": "#ef4444"})
    new_user = {
        "id": f"u_{int(datetime.now().timestamp() * 1000)}",
        "name": clean_name,
        "role": role,
        "password": password,
        "dinoColor": colors["dinoColor"],
        "scarfColor": colors["scarfColor"],
    }
    state.setdefault("users", []).append(new_user)
    state["currentUserId"] = new_user["id"]
    record_audit(state, "ACCOUNT_CREATE", f"{new_user['name']} ({new_user['role']})", "ALLOW", "Created new account")
    save_state(state)
    return {"ok": True, "user": new_user}


def login_account(state: dict, name: str, password: str) -> dict:
    clean_name = (name or "").strip()
    if not clean_name:
        return {"ok": False, "error": "Please enter a username."}
    if not password:
        return {"ok": False, "error": "Please enter a password."}

    for u in state.get("users", []):
        if u["name"].lower() == clean_name.lower():
            if u.get("password") and u["password"] != password:
                return {"ok": False, "error": "Incorrect password."}
            state["currentUserId"] = u["id"]
            record_audit(state, "LOGIN", f"{u['name']} ({u['role']})", "ALLOW", "Logged in")
            save_state(state)
            return {"ok": True, "user": u}

    return {"ok": False, "error": f'No account found for "{clean_name}". Use Create Account first.'}