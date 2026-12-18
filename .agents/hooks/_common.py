"""Shared helpers for QuizCraft Antigravity lifecycle hooks."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

FILE_EDIT_TOOLS = frozenset({"write_file", "edit_file", "write_to_file", "replace_file_content"})
WHOLE_WRITE_TOOLS = frozenset({"write_file", "write_to_file"})


def read_payload() -> dict[str, Any]:
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def get_tool_info(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    tool_call = payload.get("toolCall", {}) or {}
    name = str(tool_call.get("name") or payload.get("tool_name") or "")
    args = tool_call.get("args") or payload.get("tool_args") or {}
    if not isinstance(args, dict):
        args = {}
    return name, args


def get_target_path(args: dict[str, Any]) -> str:
    path = args.get("Path") or args.get("TargetFile") or args.get("AbsolutePath") or ""
    return str(path).replace("\\", "/")


def get_edit_content(args: dict[str, Any]) -> str:
    content = (
        args.get("Content")
        or args.get("Replacement")
        or args.get("CodeContent")
        or args.get("ReplacementContent")
        or ""
    )
    return str(content)


def is_domain_target(
    domain: str,
    args: dict[str, Any],
    tool_keywords: tuple[str, ...],
) -> bool:
    target_file = get_target_path(args).lower()
    if target_file:
        return f"{domain}/" in target_file or target_file.startswith(domain)

    cwd = str(args.get("Cwd") or "").replace("\\", "/").lower()
    cmd = str(args.get("CommandLine") or "").lower()
    if cmd or cwd:
        if domain in cwd or domain in cmd:
            return True
        if any(tool in cmd for tool in tool_keywords):
            return True
    return False


def resolve_root(payload: dict[str, Any]) -> Path:
    workspace_paths = payload.get("workspacePaths") or []
    if workspace_paths:
        return Path(workspace_paths[0])
    return Path(__file__).resolve().parent.parent.parent
