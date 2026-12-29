#!/usr/bin/env python3
"""Compare a PR's changed files to the approved spec's ## Files list (#364).

Always allows the harness-added factory/specs/issue-<N>.md. Default mode is warn
(print WARNING, exit 0). fail mode exits 1 when the PR touches an unlisted path.

  factory-file-scope.py --spec SPEC --files FILES [--mode warn|fail] [--issue N]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from factory_spec_front_matter import parse_front_matter_raw  # noqa: E402

SPEC_MARKER = "<!-- factory-spec v1 -->"
PATH_IN_BACKTICKS = re.compile(r"`([^`]+)`")
MODE_FILE = ROOT / ".factory" / "file-scope.yml"
VALID_MODES = frozenset({"warn", "fail"})


def strip_marker(text: str) -> str:
    no_bom = text.lstrip("\ufeff")
    idx = no_bom.find(SPEC_MARKER)
    if idx == -1:
        return no_bom
    return no_bom[idx + len(SPEC_MARKER) :].lstrip("\n")


def section(markdown: str, heading: str) -> str:
    m = re.search(
        rf"^##[ \t]+{re.escape(heading)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)",
        markdown,
        re.M | re.S,
    )
    return m.group(1) if m else ""


def spec_body(text: str) -> str:
    body = strip_marker(text).lstrip()
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) >= 3:
            return parts[2]
    return body


def spec_issue(text: str) -> str:
    body = strip_marker(text).lstrip()
    if not body.startswith("---"):
        return ""
    parts = body.split("---", 2)
    if len(parts) < 3:
        return ""
    data, err = parse_front_matter_raw(parts[1])
    if err or not isinstance(data, dict):
        m = re.search(r"^issue:\s*([0-9]+)\s*$", parts[1], re.M)
        return m.group(1) if m else ""
    issue = data.get("issue")
    if issue is None and isinstance(data.get("issues"), list) and data["issues"]:
        issue = data["issues"][0]
    return str(issue) if issue is not None else ""


def files_list(spec_text: str) -> set[str]:
    paths: set[str] = set()
    for line in section(spec_body(spec_text), "Files").splitlines():
        for raw in PATH_IN_BACKTICKS.findall(line):
            p = raw.strip()
            if p and "*" not in p and "?" not in p and "..." not in p:
                paths.add(p)
    return paths


def read_lines(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def resolve_mode(cli_mode: str | None) -> str:
    if cli_mode in VALID_MODES:
        return cli_mode
    env = (os.environ.get("FACTORY_FILE_SCOPE_MODE") or "").strip().lower()
    if env in VALID_MODES:
        return env
    if MODE_FILE.is_file():
        try:
            import yaml

            data = yaml.safe_load(MODE_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = None
        if isinstance(data, dict):
            m = str(data.get("mode") or "").strip().lower()
            if m in VALID_MODES:
                return m
    return "warn"


def allowed_paths(spec_text: str, issue: str) -> set[str]:
    allowed = files_list(spec_text)
    n = issue or spec_issue(spec_text)
    if n.isdigit():
        allowed.add(f"factory/specs/issue-{n}.md")
    return allowed


def extra_files(changed: list[str], allowed: set[str]) -> list[str]:
    extras: list[str] = []
    for path in changed:
        norm = path[2:] if path.startswith("./") else path
        if norm not in allowed:
            extras.append(norm)
    return extras


PATCH_PATH_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")


def patch_changed_paths(patch_text: str) -> set[str]:
    paths: set[str] = set()
    for line in patch_text.splitlines():
        match = PATCH_PATH_RE.match(line)
        if match:
            paths.add(match.group(2).lstrip("./"))
            continue
        if line.startswith("+++ b/"):
            paths.add(line[6:].strip().lstrip("./"))
    paths.discard("/dev/null")
    return paths


def extra_patch_paths(spec_text: str, patch_text: str, issue: str = "") -> list[str]:
    """Paths in the patch that are not allowed per the spec Files list (+ harness spec)."""
    n = issue or spec_issue(spec_text)
    allowed = allowed_paths(spec_text, n)
    changed = sorted(patch_changed_paths(patch_text))
    return extra_files(changed, allowed)


def main() -> int:
    parser = argparse.ArgumentParser(description="Check PR files against the spec Files list.")
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--files", type=Path, required=True, help="Changed paths, one per line")
    parser.add_argument("--mode", choices=("warn", "fail"), default=None)
    parser.add_argument("--issue", default="", help="Issue number for the harness spec path")
    args = parser.parse_args()

    if not args.spec.is_file():
        print(f"file-scope: spec not a file: {args.spec}", file=sys.stderr)
        return 2
    if not args.files.is_file():
        print(f"file-scope: files list not a file: {args.files}", file=sys.stderr)
        return 2

    spec_text = args.spec.read_text(encoding="utf-8")
    changed = read_lines(args.files)
    extras = extra_files(changed, allowed_paths(spec_text, args.issue))
    mode = resolve_mode(args.mode)
    if not extras:
        print(f"file-scope: OK ({len(changed)} changed path(s) within the spec Files list)")
        return 0

    listed = ", ".join(extras)
    msg = (
        f"file-scope: PR touches path(s) not in the spec ## Files list: {listed} "
        f"(mode {mode}; factory/specs/issue-N.md is always allowed)"
    )
    if mode == "fail":
        print(f"FAIL: {msg}")
        return 1
    print(f"WARNING: {msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
