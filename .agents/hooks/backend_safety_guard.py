"""
Backend Safety Guard Hook
Runs before a tool executes (PreToolUse).
Ensures backend safety invariants are preserved:
- Applies strictly to backend files and tasks.
- Blocks destructive operations on backend/data/*.json.
- Enforces PBKDF2 password security in auth_service.py.
"""

from __future__ import annotations

import json

from _common import (
    WHOLE_WRITE_TOOLS,
    get_edit_content,
    get_target_path,
    get_tool_info,
    is_domain_target,
    read_payload,
)

BACKEND_TOOLS = ("pytest", "uvicorn", "uv sync", "python -m app", "ruff", "mypy")


def main() -> None:
    payload = read_payload()
    name, args = get_tool_info(payload)

    if not is_domain_target("backend", args, BACKEND_TOOLS):
        print(json.dumps({"decision": "allow"}))
        return

    # Guard 1: Destructive command line check
    cmd = str(args.get("CommandLine") or "").replace("\\", "/").lower()
    if any(
        rm in cmd
        for rm in (
            "rm -rf backend/data",
            "rmdir /s /q backend/data",
            "del /s /q backend/data",
            "del /q backend/data",
        )
    ):
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Backend safety guard: Cannot recursively delete "
                        "or erase backend/data directory."
                    ),
                }
            )
        )
        return

    target_file = get_target_path(args).lower()
    code_content = get_edit_content(args)

    # Guard 2: Never blank out core backend data files on full write
    if (
        "backend/data/" in target_file
        and name in WHOLE_WRITE_TOOLS
        and len(code_content.strip()) < 2
    ):
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Backend safety guard: Cannot blank out database files in "
                        "backend/data/. They must remain valid JSON arrays."
                    ),
                }
            )
        )
        return

    # Guard 3: Prevent plain text password storage or disabling PBKDF2
    if (
        "auth_service.py" in target_file
        and ("def _hash_password" in code_content or "password_hash" in code_content)
        and "pbkdf2_hmac" not in code_content
        and len(code_content) > 100
    ):
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Backend safety guard: QuizCraft requires PBKDF2-HMAC-SHA256 "
                        "password hashing. Plaintext or weaker hashes are disallowed."
                    ),
                }
            )
        )
        return

    print(json.dumps({"decision": "allow"}))


if __name__ == "__main__":
    main()
