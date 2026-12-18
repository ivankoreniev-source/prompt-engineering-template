"""
Frontend Safety Guard Hook
Runs before a tool executes (PreToolUse).
Ensures frontend safety invariants:
- Applies strictly to frontend files and tasks.
- Disallows hardcoding backend API URLs inside components (must use config.ts).
- Disallows storing sensitive passwords in localStorage.
- Enforces that test-taking components do not leak answer keys.
"""

from __future__ import annotations

import json

from _common import (
    get_edit_content,
    get_target_path,
    get_tool_info,
    is_domain_target,
    read_payload,
)

FRONTEND_TOOLS = ("npm", "vite", "oxlint", "tsc", "prettier")


def main() -> None:
    payload = read_payload()
    _, args = get_tool_info(payload)

    if not is_domain_target("frontend", args, FRONTEND_TOOLS):
        print(json.dumps({"decision": "allow"}))
        return

    # Guard 0: Destructive command line check
    cmd = str(args.get("CommandLine") or "").replace("\\", "/").lower()
    if any(
        rm in cmd
        for rm in (
            "rm -rf frontend/src",
            "rmdir /s /q frontend/src",
            "rm -rf frontend",
            "rmdir /s /q frontend",
        )
    ):
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Frontend safety guard: Destructive deletion of "
                        "frontend source directories is blocked."
                    ),
                }
            )
        )
        return

    target_file = get_target_path(args).lower()
    code_content = get_edit_content(args)

    # Guard 1: Prevent hardcoding backend URLs in component files (except in lib/config.ts)
    if (
        "frontend/src/" in target_file
        and not target_file.endswith("config.ts")
        and ("http://localhost:8001" in code_content or "http://127.0.0.1:8001" in code_content)
    ):
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Frontend safety guard: Do not hardcode API URLs in components. "
                        "Import API_BASE_URL from '@/lib/config' instead."
                    ),
                }
            )
        )
        return

    # Guard 2: Prevent storing plain passwords in localStorage
    if "localstorage.setitem" in code_content.lower() and "password" in code_content.lower():
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Frontend safety guard: Plaintext passwords must "
                        "never be stored in localStorage."
                    ),
                }
            )
        )
        return

    # Guard 3: Prevent exposing correct answers in TakeTestPage
    if "taketestpage" in target_file and "correct_answers" in code_content:
        print(
            json.dumps(
                {
                    "decision": "deny",
                    "reason": (
                        "Frontend safety guard: TakeTestPage must not reference "
                        "correct_answers; questions must remain sanitized during test taking."
                    ),
                }
            )
        )
        return

    print(json.dumps({"decision": "allow"}))


if __name__ == "__main__":
    main()
