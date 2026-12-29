#!/usr/bin/env python3
"""Reject verification repairs that weaken pre-existing tests (#363).

Heuristic (intentionally simple): parse unified diffs for paths that look like test
files. For each removed line in the *final* patch, if that exact line text existed in
the file at ``base_ref`` and does not appear anywhere in the *first-session* patch for
that file (as a context, removal, or addition line), the repair illegally edited a line
the first worker session left untouched — usually deleting or loosening a pre-existing
test. New test files (no base content) are not checked beyond normal publish rules.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

TEST_PATH_RE = re.compile(
    r"(^|/)(tests/|test/|__tests__/)"
    r"|(^|/)tests?[-_]"
    r"|/test_[^/]+\.py$"
    r"|_[Tt]est\.py$"
    r"|/conftest\.py$"
)


def is_test_path(path: str) -> bool:
    p = path.strip().lstrip("./")
    return bool(TEST_PATH_RE.search(p))


def parse_patch_lines(patch: Path) -> dict[str, list[tuple[str, str]]]:
    """Map file path -> list of (prefix, content) for +/- and context lines in hunks."""
    out: dict[str, list[tuple[str, str]]] = {}
    if not patch.is_file():
        return out
    text = patch.read_text(encoding="utf-8", errors="replace")
    cur: str | None = None
    for raw in text.splitlines():
        if raw.startswith("diff --git "):
            cur = None
            continue
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            if path.startswith("b/"):
                path = path[2:]
            if path == "/dev/null":
                cur = None
            else:
                cur = path
                out.setdefault(cur, [])
            continue
        if cur is None or raw.startswith(("---", "@@", "\\")):
            continue
        if not raw:
            continue
        prefix = raw[0]
        if prefix in " -+":
            body = raw[1:]
            if prefix == " ":
                body = body  # context
            out[cur].append((prefix, body))
        elif raw.startswith("+"):
            out[cur].append(("+", raw[1:]))
        elif raw.startswith("-"):
            out[cur].append(("-", raw[1:]))
    return out


def removed_lines(patch_lines: dict[str, list[tuple[str, str]]], path: str) -> list[str]:
    return [body for pref, body in patch_lines.get(path, []) if pref == "-"]


def touched_line_texts(patch_lines: dict[str, list[tuple[str, str]]], path: str) -> set[str]:
    """Lines added or removed in the first session (context lines do not count)."""
    return {body for pref, body in patch_lines.get(path, []) if pref in "+-"}


def git_show(repo: Path, rev: str, path: str) -> list[str] | None:
    r = subprocess.run(
        ["git", "-C", str(repo), "show", f"{rev}:{path}"],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0:
        return None
    return r.stdout.splitlines()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--base-ref", required=True)
    parser.add_argument("--first-patch", type=Path, required=True)
    parser.add_argument("--final-patch", type=Path, required=True)
    args = parser.parse_args(argv)

    first = parse_patch_lines(args.first_patch)
    final = parse_patch_lines(args.final_patch)
    files = {p for p in final if is_test_path(p)}

    violations: list[str] = []
    for path in sorted(files):
        base_lines = git_show(args.repo, args.base_ref, path)
        if base_lines is None:
            continue
        base_set = set(base_lines)
        first_texts = touched_line_texts(first, path)
        for removed in removed_lines(final, path):
            if removed not in base_set:
                continue
            if removed in first_texts:
                continue
            violations.append(
                f"{path}: repair removed pre-existing test line not touched in the first session: {removed[:80]!r}"
            )

    if violations:
        print("verify-repair test guard: forbidden edit(s) in test files:", file=sys.stderr)
        for v in violations[:20]:
            print(f"  - {v}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())