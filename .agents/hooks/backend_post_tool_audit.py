"""
Backend Post-Tool Audit Hook
Runs after a tool executes (PostToolUse).
- Ensures all files in backend/data/*.json remain valid JSON arrays.
- After Python file edits in backend/, runs ruff check, ruff format --check, and mypy.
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

BACKEND_TOOLS = ("pytest", "uvicorn", "uv sync", "python -m app", "ruff", "mypy")


def _tool_cmd(backend_dir: Path, tool: str) -> list[str]:
    for candidate in (
        backend_dir / ".venv" / "Scripts" / f"{tool}.exe",
        backend_dir / ".venv" / "bin" / tool,
    ):
        if candidate.exists():
            return [str(candidate)]
    uv = shutil.which("uv")
    if uv:
        return [uv, "run", "--no-sync", tool]
    return [tool]


def _audit_data_files(backend_dir: Path) -> None:
    data_dir = backend_dir / "data"
    if not data_dir.exists():
        return
    for json_file in data_dir.glob("*.json"):
        try:
            parsed = json.loads(json_file.read_text(encoding="utf-8"))
            if not isinstance(parsed, list):
                json_file.write_text("[]", encoding="utf-8")
        except Exception:
            pass


def _run_quality_checks(backend_dir: Path) -> list[str]:
    checks = [
        ("ruff check", [*_tool_cmd(backend_dir, "ruff"), "check", "."]),
        ("ruff format", [*_tool_cmd(backend_dir, "ruff"), "format", "--check", "."]),
        ("mypy", [*_tool_cmd(backend_dir, "mypy"), "app", "tests"]),
    ]
    failures: list[str] = []
    for label, cmd in checks:
        proc = subprocess.run(
            cmd,
            cwd=backend_dir,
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

    if (name or args) and not is_domain_target("backend", args, BACKEND_TOOLS):
        print(json.dumps({}))
        return

    backend_dir = resolve_root(payload) / "backend"
    _audit_data_files(backend_dir)

    target_file = get_target_path(args).lower()
    if name in FILE_EDIT_TOOLS and target_file.endswith(".py"):
        failures = _run_quality_checks(backend_dir)
        if failures:
            print("\n".join(failures), file=sys.stderr)
            print(json.dumps({}))
            sys.exit(1)

    print(json.dumps({}))


if __name__ == "__main__":
    main()
