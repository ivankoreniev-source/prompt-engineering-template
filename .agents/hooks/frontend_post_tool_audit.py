"""
Frontend Post-Tool Audit Hook
Runs after a tool executes (PostToolUse).
- After source/config edits in frontend/, runs oxlint, prettier --check, and tsc -b.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from _common import (
    FILE_EDIT_TOOLS,
    get_target_path,
    get_tool_info,
    is_domain_target,
    read_payload,
    resolve_root,
)

FRONTEND_TOOLS = ("npm", "vite", "oxlint", "tsc", "prettier")
CHECKED_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".css", ".json")


def _run_quality_checks(frontend_dir: Path) -> list[str]:
    npm = shutil.which("npm") or "npm"
    checks = [
        ("oxlint", [npm, "run", "lint"]),
        ("prettier", [npm, "run", "format:check"]),
        ("tsc", [npm, "run", "typecheck"]),
    ]
    failures: list[str] = []
    for label, cmd in checks:
        proc = subprocess.run(
            cmd,
            cwd=frontend_dir,
            capture_output=True,
            text=True,
            timeout=25,
        )
        if proc.returncode != 0:
            output = (proc.stdout + "\n" + proc.stderr).strip()
            failures.append(f"[{label}] {output}")
    return failures


def main() -> None:
    payload = read_payload()
    name, args = get_tool_info(payload)

    if (name or args) and not is_domain_target("frontend", args, FRONTEND_TOOLS):
        print(json.dumps({}))
        return

    frontend_dir = resolve_root(payload) / "frontend"
    target_file = get_target_path(args).lower()
    if (
        name in FILE_EDIT_TOOLS
        and target_file.endswith(CHECKED_EXTENSIONS)
        and "node_modules/" not in target_file
        and "/dist/" not in target_file
    ):
        failures = _run_quality_checks(frontend_dir)
        if failures:
            print("\n".join(failures), file=sys.stderr)
            print(json.dumps({}))
            sys.exit(1)

    print(json.dumps({}))


if __name__ == "__main__":
    main()
