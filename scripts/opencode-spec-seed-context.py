#!/usr/bin/env python3
"""Pre-seed /oc spec worker context (#378 follow-up): repo tree, ripgrep hits, file excerpts.

Stdlib + git + rg only. Writes $OC_ARTIFACT_DIR/spec-seed.md (and lists paths in
spec-seed-files.txt for optional --file attachments). Called from opencode-spec-run.sh
before the OpenCode session so the read-only worker need not explore blindly.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_MAX_BYTES = 72_000
TREE_MAX_LINES = 220
TREE_MAX_BYTES = 14_000
MAX_FILES = 6
PER_FILE_BYTES = 10_000
PATH_RE = re.compile(r"`([^`]+)`|(?:^|[\s(])([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)")
IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")
SKIP_TOP = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "this",
        "that",
        "issue",
        "spec",
        "from",
        "into",
        "when",
        "what",
        "which",
        "have",
        "will",
        "must",
        "should",
        "factory",
        "scripts",
        "github",
        "worker",
        "harness",
        "read",
        "only",
        "change",
        "changes",
        "file",
        "files",
    }
)


def die(msg: str, code: int = 1) -> None:
    print(f"spec-seed: {msg}", file=sys.stderr)
    sys.exit(code)


def clip_bytes(text: str, limit: int) -> str:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    keep = max(limit - 48, 0)
    return raw[:keep].decode("utf-8", errors="ignore") + f"\n[truncated {len(raw) - keep} bytes]"


def repo_tree(repo: Path) -> str:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return "(git ls-files unavailable)\n"
    lines = [ln for ln in out.splitlines() if ln.strip()]
    lines.sort()
    body = "\n".join(lines[:TREE_MAX_LINES])
    if len(lines) > TREE_MAX_LINES:
        body += f"\n... ({len(lines) - TREE_MAX_LINES} more paths omitted)\n"
    return clip_bytes(body + "\n", TREE_MAX_BYTES)


def issue_text_from_context(context: str) -> str:
    return context


def collect_paths_and_terms(text: str) -> tuple[list[str], list[str]]:
    paths: list[str] = []
    seen_p: set[str] = set()
    for m in PATH_RE.finditer(text):
        p = (m.group(1) or m.group(2) or "").strip().lstrip("./")
        if not p or ".." in p or p.startswith("http"):
            continue
        if len(p) > 200:
            continue
        if p not in seen_p:
            seen_p.add(p)
            paths.append(p)
    terms: list[str] = []
    seen_t: set[str] = set()
    for m in IDENT_RE.finditer(text):
        w = m.group(0)
        low = w.lower()
        if low in SKIP_TOP or low.isdigit():
            continue
        if len(w) < 4 and "/" not in w:
            continue
        if w not in seen_t:
            seen_t.add(w)
            terms.append(w)
    terms.sort(key=len, reverse=True)
    return paths[:24], terms[:18]


def rg_hits(repo: Path, pattern: str) -> list[str]:
    if not pattern or len(pattern) > 80:
        return []
    try:
        proc = subprocess.run(
            ["rg", "-l", "--fixed-strings", "--max-count", "1", pattern, "."],
            cwd=str(repo),
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.TimeoutExpired):
        return []
    if proc.returncode not in (0, 1):
        return []
    lines = [ln.strip().lstrip("./") for ln in proc.stdout.splitlines() if ln.strip()]
    return lines[:12]


def score_candidates(repo: Path, paths: list[str], terms: list[str]) -> list[str]:
    ranked: list[tuple[int, str]] = []
    seen: set[str] = set()

    def add(path: str, weight: int) -> None:
        path = path.lstrip("./")
        if not path or path in seen or ".." in path:
            return
        full = repo / path
        if not full.is_file():
            return
        seen.add(path)
        ranked.append((weight, path))

    for p in paths:
        add(p, 100)
    for term in terms:
        for hit in rg_hits(repo, term):
            add(hit, 40 + min(len(term), 20))
    ranked.sort(key=lambda x: (-x[0], x[1]))
    return [p for _, p in ranked[:MAX_FILES]]


def excerpt_file(path: Path) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return "(unreadable)\n"
    if len(data) > PER_FILE_BYTES:
        data = data[:PER_FILE_BYTES]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "(binary file omitted)\n"
    return clip_bytes(text, PER_FILE_BYTES)


def example_spec_path(repo: Path) -> str | None:
    specs = sorted(repo.glob("factory/specs/issue-*.md"))
    if not specs:
        return None
    return str(specs[-1].relative_to(repo)).replace("\\", "/")


def build_seed(repo: Path, context: str, max_bytes: int) -> tuple[str, list[str]]:
    paths, terms = collect_paths_and_terms(context)
    chosen = score_candidates(repo, paths, terms)
    ex = example_spec_path(repo)
    if ex and ex not in chosen:
        chosen = [ex] + chosen
        chosen = chosen[:MAX_FILES]

    parts = [
        "## Pre-seeded repository context (harness-generated; do not re-explore blindly)\n",
        "Use the excerpts below instead of broad glob/grep. You may still read paths named in the issue.\n",
        "\n### Repository file list (git ls-files, capped)\n",
        "```text\n",
        repo_tree(repo),
        "```\n",
    ]
    attach: list[str] = []
    if chosen:
        parts.append("\n### File excerpts (read these first)\n")
        for rel in chosen:
            full = repo / rel
            parts.append(f"\n#### `{rel}`\n```\n")
            parts.append(excerpt_file(full))
            if not parts[-1].endswith("\n"):
                parts.append("\n")
            parts.append("```\n")
            attach.append(rel)
    else:
        parts.append("\n(no matching repository files pre-loaded; keep reads minimal)\n")

    body = "".join(parts)
    if len(body.encode()) > max_bytes:
        body = clip_bytes(body, max_bytes)
    return body, attach


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--context", required=True, help="issue-context.md from build-context")
    ap.add_argument("--repo-root", default=".", type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    args = ap.parse_args()
    ctx_path = Path(args.context)
    if not ctx_path.is_file():
        die(f"missing context file {ctx_path}")
    repo = args.repo_root.resolve()
    context = ctx_path.read_text(encoding="utf-8", errors="replace")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    seed, attach = build_seed(repo, context, args.max_bytes)
    (args.out_dir / "spec-seed.md").write_text(seed, encoding="utf-8")
    (args.out_dir / "spec-seed-files.txt").write_text("\n".join(attach) + ("\n" if attach else ""), encoding="utf-8")
    meta = {"bytes": len(seed.encode()), "files": len(attach), "paths": attach}
    (args.out_dir / "spec-seed-meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"spec-seed: {meta['bytes']} bytes, {meta['files']} excerpt(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())