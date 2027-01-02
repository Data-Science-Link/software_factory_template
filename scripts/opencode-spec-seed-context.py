#!/usr/bin/env python3
"""Pre-seed /oc spec worker context (#378): repo tree, git-grep hits, file excerpts.

Stdlib + git only. Writes $OC_ARTIFACT_DIR/spec-seed.md (inlined into the spec prompt).
Called from opencode-spec-run.sh before the OpenCode session.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_MAX_BYTES = 15_000
TREE_MAX_LINES = 40
TREE_MAX_BYTES = 4_000
MAX_FILES = 5
PER_FILE_BYTES = 6_000
AGENTS_MD_MAX_BYTES = 3_072
PATH_RE = re.compile(r"`([^`]+)`|(?:^|[\s(])([A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)")
IDENT_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]{2,}\b")
EXCLUDE_PREFIXES = ("factory/specs/", "factory/runs/", "docs/")
LOCKFILE_NAMES = frozenset(
    {
        "package-lock.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "Cargo.lock",
        "poetry.lock",
        "Gemfile.lock",
    }
)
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


def root_doc_basename(name: str) -> bool:
    if name == "FILES.md":
        return True
    for prefix in ("README", "ROADMAP", "CHANGELOG"):
        if name == prefix or name.startswith(prefix + ".") or name.startswith(prefix + "_"):
            return True
    return False


def excluded_path(path: str) -> bool:
    path = path.lstrip("./")
    if not path:
        return True
    if path.split("/")[-1] in LOCKFILE_NAMES:
        return True
    if "/" not in path and root_doc_basename(path.split("/")[-1]):
        return True
    return any(path.startswith(p) for p in EXCLUDE_PREFIXES)


def agents_md_too_large(repo: Path, path: str) -> bool:
    base = path.rsplit("/", 1)[-1]
    if base != "AGENTS.md":
        return False
    full = repo / path
    try:
        return full.is_file() and full.stat().st_size > AGENTS_MD_MAX_BYTES
    except OSError:
        return True


def list_tracked(repo: Path) -> list[str]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    rows: list[str] = []
    for ln in out.splitlines():
        ln = ln.strip()
        if not ln or excluded_path(ln) or agents_md_too_large(repo, ln):
            continue
        rows.append(ln)
    return rows


def repo_tree(repo: Path, focus_dirs: list[str]) -> str:
    lines = list_tracked(repo)
    if not lines:
        return "(git ls-files unavailable)\n"
    if focus_dirs:
        ordered: list[str] = []
        seen: set[str] = set()
        for d in focus_dirs:
            d = d.rstrip("/") + "/"
            for ln in lines:
                if ln.startswith(d) and ln not in seen:
                    seen.add(ln)
                    ordered.append(ln)
        for ln in sorted(lines):
            if ln not in seen:
                ordered.append(ln)
        lines = ordered
    else:
        lines.sort()
    body = "\n".join(lines[:TREE_MAX_LINES])
    if len(lines) > TREE_MAX_LINES:
        body += f"\n... ({len(lines) - TREE_MAX_LINES} more paths omitted)\n"
    return clip_bytes(body + "\n", TREE_MAX_BYTES)


def collect_paths_and_terms(text: str) -> tuple[list[str], list[str]]:
    paths: list[str] = []
    seen_p: set[str] = set()
    for m in PATH_RE.finditer(text):
        p = (m.group(1) or m.group(2) or "").strip().lstrip("./")
        if not p or ".." in p or p.startswith("http") or excluded_path(p):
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


def git_grep_hits(repo: Path, pattern: str) -> list[str]:
    if not pattern or len(pattern) > 80:
        return []
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo), "grep", "-l", "-F", "-i", "--", pattern],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"spec-seed: git grep failed for {pattern!r}: {exc}", file=sys.stderr)
        return []
    if proc.returncode not in (0, 1):
        err = (proc.stderr or proc.stdout or "").strip()
        if err:
            print(f"spec-seed: git grep exit {proc.returncode} for {pattern!r}: {err[:400]}", file=sys.stderr)
        return []
    lines = []
    for ln in proc.stdout.splitlines():
        ln = ln.strip().lstrip("./")
        if ln and not excluded_path(ln):
            lines.append(ln)
    return lines[:12]


def score_candidates(repo: Path, paths: list[str], terms: list[str]) -> list[str]:
    ranked: list[tuple[int, str]] = []
    seen: set[str] = set()

    def add(path: str, weight: int) -> None:
        path = path.lstrip("./")
        if not path or path in seen or ".." in path or excluded_path(path):
            return
        if agents_md_too_large(repo, path):
            return
        full = repo / path
        if not full.is_file():
            return
        seen.add(path)
        ranked.append((weight, path))

    for p in paths:
        add(p, 100)
    for term in terms:
        for hit in git_grep_hits(repo, term):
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


def focus_dirs_from(paths: list[str]) -> list[str]:
    dirs: list[str] = []
    seen: set[str] = set()
    for p in paths:
        if "/" not in p:
            continue
        d = p.rsplit("/", 1)[0] + "/"
        if d not in seen:
            seen.add(d)
            dirs.append(d)
    return dirs


def build_seed(repo: Path, context: str, max_bytes: int) -> tuple[str, list[str]]:
    paths, terms = collect_paths_and_terms(context)
    chosen = score_candidates(repo, paths, terms)
    focus = focus_dirs_from(paths + chosen)

    parts = [
        "## Pre-seeded repository context (harness-generated; do not re-explore blindly)\n",
        "Use the excerpts below instead of broad glob/grep. You may still read paths named in the issue.\n",
        "\n### Repository file list (git ls-files, capped)\n",
        "```text\n",
        repo_tree(repo, focus),
        "```\n",
    ]
    excerpt_paths: list[str] = []
    if chosen:
        parts.append("\n### File excerpts (read these first)\n")
        for rel in chosen:
            full = repo / rel
            parts.append(f"\n#### `{rel}`\n```\n")
            parts.append(excerpt_file(full))
            if not parts[-1].endswith("\n"):
                parts.append("\n")
            parts.append("```\n")
            excerpt_paths.append(rel)
    else:
        parts.append("\n(no matching repository files pre-loaded; keep reads minimal)\n")

    body = "".join(parts)
    if len(body.encode()) > max_bytes:
        body = clip_bytes(body, max_bytes)
    return body, excerpt_paths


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
    args.out_dir.mkdir(parents=True, exist_ok=True)
    context = ctx_path.read_text(encoding="utf-8", errors="replace")
    seed, paths = build_seed(repo, context, args.max_bytes)
    (args.out_dir / "spec-seed.md").write_text(seed, encoding="utf-8")
    meta = {"bytes": len(seed.encode()), "files": len(paths), "paths": paths}
    (args.out_dir / "spec-seed-meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"spec-seed: {meta['bytes']} bytes, {meta['files']} excerpt(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())