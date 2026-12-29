#!/usr/bin/env python3
"""Export one OpenCode session to sanitized JSON with per-tool input_hash fields.

Reads the raw export only in memory (never written to disk), hashes each tool's input,
then merges short hashes into the sanitized export stdout. Used by opencode-run-meter.sh.
Stdlib only; no network.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from typing import Any


def short_input_hash(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:12]


def tool_input_hashes(export: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    messages = export.get("messages")
    if not isinstance(messages, list):
        return out
    for message in messages:
        if not isinstance(message, dict):
            continue
        parts = message.get("parts")
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict) or part.get("type") != "tool":
                continue
            pid = part.get("id")
            if not isinstance(pid, str) or not pid:
                continue
            state = part.get("state")
            if not isinstance(state, dict):
                continue
            inp = state.get("input")
            if inp is None:
                continue
            if isinstance(inp, dict) and inp.get("redacted"):
                continue
            out[pid] = short_input_hash(inp)
    return out


def merge_input_hashes(sanitized: dict[str, Any], hashes: dict[str, str]) -> None:
    messages = sanitized.get("messages")
    if not isinstance(messages, list):
        return
    for message in messages:
        if not isinstance(message, dict):
            continue
        parts = message.get("parts")
        if not isinstance(parts, list):
            continue
        for part in parts:
            if not isinstance(part, dict) or part.get("type") != "tool":
                continue
            pid = part.get("id")
            if not isinstance(pid, str) or pid not in hashes:
                continue
            state = part.get("state")
            if not isinstance(state, dict):
                state = {}
                part["state"] = state
            state["input_hash"] = hashes[pid]


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: opencode-session-export.py <session-id> <repo-dir>", file=sys.stderr)
        return 2
    session_id, repo_dir = sys.argv[1], sys.argv[2]
    oc = os.environ.get("OPENCODE_BIN", "opencode")
    try:
        raw = subprocess.run(
            [oc, "export", session_id],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        san = subprocess.run(
            [oc, "export", session_id, "--sanitize"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except (OSError, subprocess.SubprocessError, subprocess.TimeoutExpired):
        return 1
    try:
        raw_data = json.loads(raw.stdout)
        san_data = json.loads(san.stdout)
    except json.JSONDecodeError:
        return 1
    merge_input_hashes(san_data, tool_input_hashes(raw_data))
    json.dump(san_data, sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())