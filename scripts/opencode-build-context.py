#!/usr/bin/env python3
"""Job A helper: fetch issue context for the /oc worker prompt (read-only token, stdlib + spec checker).

Writes to --out-dir (default $OC_ARTIFACT_DIR):
  issue-context.md   issue title/body, latest owner-approved spec, recent owner comments (capped)
  context-meta.txt   spec_comment_id=<id|none>, spec_sha256 and sizes; read by agent-run and publish
  issue-labels.txt   the issue's label names from the API, one per line (may be empty); the
                     /oc spec run's structured risk signal (#153: label risk:high -> V4 Pro)
  issue-comments.json  trimmed comment list for spend preflight (#115); fields only run start reads
  spec.md            only when an approved spec exists: the exact spec (marker line on, LF line
                     ends, one trailing newline). The harness commits it as
                     factory/specs/issue-<N>.md; the worker never copies it by hand (#75).

Only comments with author_association OWNER count. The spec is the latest owner comment that
contains the factory-spec marker and has front matter status: approved; it must pass
factory-spec-check.py or this script exits 1 (fail closed). No spec -> issue body only.
Live mode uses `gh api` (GH_TOKEN from the workflow step). --from-json reads a fixture instead.

--print-spec <comment id>: fetch that one comment again, re-run the same checks (owner, marker,
status approved, factory-spec-check.py, belongs to --issue) and print the canonical spec text to
stdout. Publish uses it to confirm the committed spec file is that exact text. Exit 3 (not 1)
when the token may not read issue comments (HTTP 403), so publish can fall back to
--check-spec-file <path>: re-validate a saved canonical spec (job A's spec.md) and print it.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

MARKER = "<!-- factory-spec v1 -->"
END = "=== END ISSUE CONTEXT ==="
HERE = Path(__file__).resolve().parent


def die(msg: str) -> None:
    print(f"build-context: FAIL — {msg}", file=sys.stderr)
    sys.exit(1)


def read_fixture(path: str) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        die(f"cannot read fixture {path}: {exc}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        die(f"fixture {path} is not valid JSON ({exc.msg} at char {exc.pos})")
    if not isinstance(data, dict):
        die(f"fixture {path} must be a JSON object")
    return data


def gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout


def load(args: argparse.Namespace) -> tuple[dict, list]:
    if args.from_json:
        data = read_fixture(args.from_json)
        issue = data.get("issue")
        if not isinstance(issue, dict):
            die('fixture is missing a JSON object "issue"')
        raw = data.get("comments", [])
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            die('fixture "comments" must be a JSON array (or omitted)')
        comments = [c for c in raw if isinstance(c, dict)]
        return issue, comments
    repo, n = args.repo, args.issue
    issue = json.loads(gh(f"repos/{repo}/issues/{n}"))
    lines = gh("--paginate", "--jq", ".[]", f"repos/{repo}/issues/{n}/comments?per_page=100")
    return issue, [json.loads(line) for line in lines.splitlines() if line.strip()]


def is_owner(c: dict) -> bool:
    return c.get("author_association") == "OWNER"


def spec_text(body: str) -> str:
    """Spec from the marker on (text before the marker is tolerated and dropped)."""
    return body[body.index(MARKER):]


def canonical_spec(body: str) -> str:
    """Exact spec file text: from the marker on, LF line ends, one trailing newline."""
    return spec_text(body.replace("\r\n", "\n")).rstrip() + "\n"


def says_approved(text: str) -> bool:
    rest = text.replace("\r\n", "\n").split(MARKER, 1)[1].lstrip()
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(\n|$)", rest, re.S)
    return bool(m and re.search(r"^status:\s*[\"']?approved[\"']?\s*$", m.group(1), re.M))


def load_spec_check():
    """Load factory-spec-check.py via importlib (must register sys.modules before exec for dataclasses)."""
    name = "factory_spec_check_mod"
    spec = importlib.util.spec_from_file_location(name, HERE / "factory-spec-check.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except ImportError as exc:
        die(f"cannot load factory-spec-check.py ({exc}); install requirements-factory.txt")
    return mod


def canonical_factory_spec_source(fm: dict[str, Any] | None, repo_root: Path) -> Path | None:
    if not fm or fm.get("issue") is None:
        return None
    return repo_root / "factory" / "specs" / f"issue-{fm.get('issue')}.md"


def check_spec(text: str, repo_root: Path) -> None:
    mod = load_spec_check()
    body = mod.strip_comment_wrapper(text)
    fm, _ = mod.split_front_matter(body)
    repo = mod.resolve_product_repo_root(repo_root)
    errors = mod.validate_text(
        body,
        source=canonical_factory_spec_source(fm, repo),
        repo_root=repo,
    )
    if not errors and (not fm or fm.get("status") != "approved"):
        errors.append("front matter status is not approved")
    if errors:
        die("approved spec comment is malformed:\n  " + "\n  ".join(errors))


def spec_files_read_list(spec: str) -> str:
    """Explicit read list from the approved spec's ## Files section (#363)."""
    mod = load_spec_check()
    body = mod.strip_comment_wrapper(spec)
    paths = mod.files_section_paths(mod.section(body, "Files"))
    lines = [
        "\n## Spec files to read first\n",
        "Open these paths first (from the approved spec ## Files). Do not browse unrelated directories.\n",
    ]
    if not paths:
        lines.append("\n(no exact paths listed)\n")
    else:
        seen: set[str] = set()
        for intent, path in paths:
            if path in seen:
                continue
            seen.add(path)
            lines.append(f"- {intent}: `{path}`\n")
    return "".join(lines)


def clean(s: str | None) -> str:
    return (s or "").replace("\r\n", "\n").replace(END, "[removed delimiter]").strip()


def clip(s: str, limit: int) -> str:
    b = s.encode("utf-8")
    if len(b) <= limit:
        return s
    keep = max(limit - 60, 0)
    return b[:keep].decode("utf-8", "ignore") + f"\n[truncated {len(b) - keep} bytes]"


def print_spec(args: argparse.Namespace, repo_root: Path) -> int:
    cid = str(args.print_spec)
    if not cid.isdigit():
        die("--print-spec needs a numeric comment id")
    if args.from_json:
        _, comments = load(args)
        found = [c for c in comments if str(c.get("id")) == cid]
        if not found:
            die(f"comment {cid} not in fixture")
        c = found[0]
    else:
        if not (args.repo and args.issue):
            die("--print-spec needs --repo and --issue")
        try:
            c = json.loads(gh(f"repos/{args.repo}/issues/comments/{cid}"))
        except subprocess.CalledProcessError as exc:
            if "HTTP 403" in (exc.stderr or ""):
                # The job token can't read issue comments (no issues: read). Exit 3 so the caller
                # can fall back to --check-spec-file on job A's copy and say so in the PR.
                print(f"opencode-build-context: no permission to read comment {cid} (HTTP 403)", file=sys.stderr)
                return 3
            die(f"cannot fetch spec comment {cid}: {(exc.stderr or '').strip()[:200]}")
        if not str(c.get("issue_url", "")).endswith(f"/issues/{args.issue}"):
            die(f"comment {cid} does not belong to issue #{args.issue}")
    body = c.get("body") or ""
    if not is_owner(c) or MARKER not in body or not says_approved(spec_text(body)):
        die(f"comment {cid} is not an owner-approved spec comment")
    text = canonical_spec(body)
    check_spec(text, repo_root)
    sys.stdout.write(text)
    return 0


def check_spec_file(path: str, repo_root: Path) -> int:
    """Fallback for --print-spec: validate a saved canonical spec (job A's spec.md) and print it."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        die(f"cannot read spec file {path}: {exc}")
    if not text.startswith(MARKER) or not says_approved(text):
        die(f"{path} is not an approved spec (marker on line 1, status approved)")
    if canonical_spec(text) != text:
        die(f"{path} is not in canonical form")
    check_spec(text, repo_root)
    sys.stdout.write(text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Product repo root for factory/specs/ tracking (default: GITHUB_WORKSPACE or template)",
    )
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--issue", default=os.environ.get("OC_ISSUE_NUMBER"))
    ap.add_argument("--out-dir", default=os.environ.get("OC_ARTIFACT_DIR"))
    ap.add_argument("--from-json", help="fixture: {\"issue\": {...}, \"comments\": [...]} (gh API shape)")
    ap.add_argument("--max-bytes", type=int, default=60000)
    ap.add_argument("--max-comments", type=int, default=5)
    ap.add_argument("--comment-bytes", type=int, default=1500)
    ap.add_argument("--print-spec", metavar="COMMENT_ID", help="print the canonical spec of this comment")
    ap.add_argument("--check-spec-file", metavar="PATH", help="validate a saved canonical spec and print it")
    args = ap.parse_args()
    repo_root = load_spec_check().resolve_product_repo_root(args.repo_root)
    if args.issue and not str(args.issue).isdigit():
        die("issue number must be digits")
    if args.check_spec_file is not None:
        return check_spec_file(args.check_spec_file, repo_root)
    if args.print_spec is not None:
        return print_spec(args, repo_root)
    if not args.out_dir or not (args.from_json or (args.repo and args.issue)):
        die("need --out-dir and either --from-json or --repo/--issue")

    issue, comments = load(args)
    owner = [c for c in comments if is_owner(c)]
    specs = [c for c in owner if MARKER in (c.get("body") or "")]
    approved = [c for c in specs if says_approved(spec_text(c["body"]))]
    spec = approved[-1] if approved else None

    parts = [f"## Issue #{issue.get('number', args.issue)}: {clean(issue.get('title'))}\n"]
    spec_block, spec_id, canonical = "", "none", None
    if spec:
        text = spec_text(clean(spec["body"]))
        check_spec(text, repo_root)
        canonical = canonical_spec(spec["body"])
        check_spec(canonical, repo_root)
        spec_id = str(spec["id"])
        spec_block = (
            f"\n## Approved spec (owner comment {spec_id})\n\n{text}\n"
            + spec_files_read_list(canonical)
        )
    else:
        spec_block = "\n## Approved spec\n\nNo approved spec comment found; work from the issue body and the /oc instruction.\n"

    budget = args.max_bytes - len(parts[0].encode()) - len(spec_block.encode()) - 200
    if budget < 500:
        die(f"approved spec alone exceeds the {args.max_bytes}-byte context cap")
    body = clip(clean(issue.get("body")), budget)
    parts.append(f"\n### Issue body\n\n{body}\n")
    parts.append(spec_block)
    budget -= len(parts[1].encode())

    recent = [c for c in owner if c is not spec and MARKER not in (c.get("body") or "")
              and not (c.get("body") or "").lstrip().startswith("/oc")][-args.max_comments:]
    shown = []
    for c in reversed(recent):  # newest first, so the cap drops the oldest
        item = f"\n- comment {c.get('id')} ({c.get('created_at', '')}):\n\n{clip(clean(c.get('body')), args.comment_bytes)}\n"
        if len(item.encode()) > budget:
            break
        shown.insert(0, item)
        budget -= len(item.encode())
    parts.append(f"\n## Recent owner comments ({len(shown)})\n" + "".join(shown))

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ctx = "".join(parts)
    (out / "issue-context.md").write_text(ctx, encoding="utf-8")
    names = [clean(lb.get("name") if isinstance(lb, dict) else lb).replace("\n", " ").strip()
             for lb in (issue.get("labels") or [])]
    (out / "issue-labels.txt").write_text("".join(f"{n}\n" for n in names if n), encoding="utf-8")
    spec_sha = "none"
    if canonical is not None:
        (out / "spec.md").write_bytes(canonical.encode("utf-8"))
        spec_sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    spend_rows = [
        {
            "user": {"login": (c.get("user") or {}).get("login")},
            "author_association": c.get("author_association"),
            "created_at": c.get("created_at"),
            "body": c.get("body"),
        }
        for c in comments
        if isinstance(c, dict)
    ]
    (out / "issue-comments.json").write_text(
        json.dumps(spend_rows, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (out / "context-meta.txt").write_text(
        f"spec_comment_id={spec_id}\nspec_sha256={spec_sha}\ncontext_bytes={len(ctx.encode())}\n"
        f"owner_comments={len(shown)}\n",
        encoding="utf-8")
    msg = f"approved spec comment {spec_id}" if spec else "no approved spec found"
    print(f"build-context: {msg}; {len(ctx.encode())} bytes; {len(shown)} owner comment(s)")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"- Issue context: {msg}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
