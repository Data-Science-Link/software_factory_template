#!/usr/bin/env python3
"""Unified context helpers for /oc: issue context, fix context, spec pre-seed.

Entry points (stable names for workflows and tests):
  opencode-build-context.py      — issue body + approved spec
  opencode-build-fix-context.py  — PR fix context
  opencode-spec-seed-context.py  — spec worker pre-seed

Implementation is consolidated here; the three names above are thin shims.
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
import tempfile
from datetime import datetime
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


def main_issue(argv: list[str] | None = None) -> int:
    saved_argv = None
    if argv is not None:
        saved_argv = sys.argv
        sys.argv = argv
    try:
        return _main_issue_body()
    finally:
        if saved_argv is not None:
            sys.argv = saved_argv


def _main_issue_body() -> int:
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




# --- fix context ---
BRANCH_RE = re.compile(r"^oc/issue-([1-9][0-9]{0,8})-([0-9]{1,20})$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
FIX_END = "=== END PR CONTEXT ==="
FIX_ISSUE_END = "=== END ISSUE CONTEXT ==="


def die_fix(msg: str) -> None:
    print(f"build-fix-context: FAIL — {msg}", file=sys.stderr)
    sys.exit(1)


def read_fixture(path: str) -> dict:
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        die_fix(f"cannot read fixture {path}: {exc}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        die_fix(f"fixture {path} is not valid JSON ({exc.msg} at char {exc.pos})")
    if not isinstance(data, dict):
        die_fix(f"fixture {path} must be a JSON object")
    return data


def gh(*args: str) -> str:
    return subprocess.run(["gh", "api", *args], check=True, capture_output=True, text=True).stdout


def gh_list(path: str) -> list:
    out = gh("--paginate", "--jq", ".[]", path)
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def when(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def guard(pr: dict, repo: str, expect_head: str | None) -> dict:
    """Refuse anything but an open same-repo oc/issue-<N>-<run_id> PR into the default branch."""
    if not isinstance(pr, dict) or not pr.get("number"):
        die_fix("no pull request data")
    head, base = pr.get("head") or {}, pr.get("base") or {}
    head_repo, base_repo = head.get("repo") or {}, base.get("repo") or {}
    if pr.get("state") != "open":
        die_fix(f"PR #{pr['number']} is not open")
    if not head_repo or head_repo.get("fork") or head_repo.get("full_name") != repo \
            or base_repo.get("full_name") != repo:
        die_fix("PR head is not a branch of this repository (forks are refused)")
    ref = head.get("ref") or ""
    m = BRANCH_RE.match(ref)
    if not m:
        die_fix(f"head branch {ref!r} does not match oc/issue-<N>-<run_id>")
    default = base_repo.get("default_branch") or "main"
    if base.get("ref") != default:
        die_fix(f"PR base {base.get('ref')!r} is not the default branch {default!r}")
    sha = head.get("sha") or ""
    if not SHA_RE.match(sha):
        die_fix("PR head SHA is missing or malformed")
    if expect_head is not None:
        if not SHA_RE.match(expect_head):
            die_fix("expected head SHA is malformed")
        if sha != expect_head:
            die_fix(f"PR head moved since job A (expected {expect_head[:12]}, now {sha[:12]}); refusing")
    return {"pr_number": str(pr["number"]), "issue_number": m.group(1), "head_ref": ref,
            "head_sha": sha, "base_ref": default}


def clean(s: str | None) -> str:
    return ((s or "").replace("\r\n", "\n").replace(FIX_END, "[removed delimiter]")
            .replace(FIX_ISSUE_END, "[removed delimiter]").strip())


def clip(s: str, limit: int) -> str:
    b = s.encode("utf-8")
    if len(b) <= limit:
        return s
    keep = max(limit - 60, 0)
    return b[:keep].decode("utf-8", "ignore") + f"\n[truncated {len(b) - keep} bytes]"


def owner_items(data: dict, owner: str, since: datetime | None) -> list[tuple[datetime, str, str]]:
    """(time, label, body) for owner comments/reviews after `since`, oldest first."""
    def counts(c: dict, stamp: str | None) -> bool:
        user = (c.get("user") or {}).get("login")
        body = (c.get("body") or "").strip()
        t = when(stamp)
        return (user == owner and c.get("author_association") == "OWNER" and body
                and not body.startswith("/oc") and t is not None and (since is None or t > since))

    items = []
    for r in data.get("reviews") or []:
        if counts(r, r.get("submitted_at")):
            items.append((when(r["submitted_at"]), f"review {r.get('id')} ({r.get('state', '')}, {r['submitted_at']})", r["body"]))
    for c in data.get("review_comments") or []:
        if counts(c, c.get("created_at")):
            loc = f"{c.get('path', '?')}:{c.get('line') or c.get('original_line') or '?'}"
            items.append((when(c["created_at"]), f"inline comment {c.get('id')} on {loc} ({c['created_at']})", c["body"]))
    for c in data.get("pr_comments") or []:
        if counts(c, c.get("created_at")):
            items.append((when(c["created_at"]), f"PR comment {c.get('id')} ({c['created_at']})", c["body"]))
    items.sort(key=lambda x: x[0])
    return items


def issue_context(args: argparse.Namespace, data: dict, issue: str, tmp: Path) -> tuple[str, str, bytes | None]:
    """Reuse opencode-build-context.py for the linked issue (body + approved spec)."""
    out = tmp / "issue"
    fx = tmp / "issue-fixture.json"
    if args.from_json:
        fx.write_text(json.dumps({"issue": data["issue"], "comments": data.get("issue_comments") or []}),
                      encoding="utf-8")
        argv = [sys.argv[0], "--from-json", str(fx), "--out-dir", str(out), "--max-bytes", str(args.issue_bytes)]
    else:
        argv = [sys.argv[0], "--repo", args.repo, "--issue", issue, "--out-dir", str(out), "--max-bytes", str(args.issue_bytes)]
    env_summary = os.environ.pop("GITHUB_STEP_SUMMARY", None)
    try:
        rc = main_issue(argv)
    finally:
        if env_summary is not None:
            os.environ["GITHUB_STEP_SUMMARY"] = env_summary
    if rc != 0:
        die_fix("linked issue context failed (see build-context output above)")
    meta = (out / "context-meta.txt").read_text(encoding="utf-8")
    m = re.search(r"^spec_comment_id=(\S+)$", meta, re.M)
    spec = out / "spec.md"
    return ((out / "issue-context.md").read_text(encoding="utf-8"), (m.group(1) if m else "none"),
            spec.read_bytes() if spec.is_file() else None)


def main_fix() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    ap.add_argument("--pr", default=os.environ.get("OC_PR_NUMBER"))
    ap.add_argument("--out-dir", default=os.environ.get("OC_ARTIFACT_DIR"))
    ap.add_argument("--from-json", help="fixture file (see module docstring)")
    ap.add_argument("--check-pr", action="store_true", help="guard only; print facts")
    ap.add_argument("--expect-head", help="refuse if the PR head SHA is not this")
    ap.add_argument("--max-bytes", type=int, default=30000, help="cap for the PR section")
    ap.add_argument("--issue-bytes", type=int, default=40000, help="cap for the issue section")
    ap.add_argument("--max-comments", type=int, default=12)
    ap.add_argument("--comment-bytes", type=int, default=4000)
    ap.add_argument("--max-files", type=int, default=100)
    args = ap.parse_args()
    if not args.repo or not re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", args.repo):
        die_fix("need --repo owner/name")
    if not args.from_json and not (args.pr and str(args.pr).isdigit()):
        die_fix("need --pr <digits> or --from-json")
    owner = args.repo.split("/")[0]

    if args.from_json:
        data = read_fixture(args.from_json)
        if not isinstance(data.get("pr"), dict):
            die_fix('fixture is missing a JSON object "pr"')
        if not args.check_pr and not isinstance(data.get("issue"), dict):
            die_fix('fixture is missing a JSON object "issue"')
    else:
        data = {"pr": json.loads(gh(f"repos/{args.repo}/pulls/{args.pr}"))}
    if args.pr and str((data.get("pr") or {}).get("number")) != str(args.pr):
        die_fix("fetched PR number does not match --pr")
    facts = guard(data.get("pr") or {}, args.repo, args.expect_head)
    if args.check_pr:
        for k, v in facts.items():
            print(f"{k}={v}")
        return 0
    if not args.out_dir:
        die_fix("need --out-dir")

    n, sha = facts["pr_number"], facts["head_sha"]
    if not args.from_json:
        data["head_commit_date"] = gh("--jq", ".commit.committer.date", f"repos/{args.repo}/commits/{sha}").strip()
        data["files"] = gh_list(f"repos/{args.repo}/pulls/{n}/files?per_page=100")
        data["reviews"] = gh_list(f"repos/{args.repo}/pulls/{n}/reviews?per_page=100")
        data["review_comments"] = gh_list(f"repos/{args.repo}/pulls/{n}/comments?per_page=100")
        data["pr_comments"] = gh_list(f"repos/{args.repo}/issues/{n}/comments?per_page=100")
    since = when(data.get("head_commit_date"))
    if since is None:
        die_fix("cannot read the head commit date (needed for 'since the last push')")

    pr = data["pr"]
    head = (f"## Pull request #{n}: {clean(pr.get('title'))}\n\n"
            f"Branch {facts['head_ref']} at {sha} (base {facts['base_ref']}); "
            f"linked issue #{facts['issue_number']}. Your working tree is this PR head.\n")
    files = data.get("files") or []
    lines = [f"- {clean(f.get('filename'))} ({f.get('status', '?')}, +{f.get('additions', 0)}/-{f.get('deletions', 0)})"
             for f in files[:args.max_files]]
    more = f"\n- ... {len(files) - args.max_files} more file(s) not shown" if len(files) > args.max_files else ""
    files_block = f"\n### Files changed in this PR ({len(files)})\n\n" + "\n".join(lines) + more + "\n"
    budget = args.max_bytes - len(head.encode()) - 300
    files_block = clip(files_block, max(budget // 3, 500))
    budget -= len(files_block.encode())

    items = owner_items(data, owner, since)[-args.max_comments:]
    shown: list[str] = []
    for _, label, body in reversed(items):  # newest first, so the cap drops the oldest
        item = f"\n- {label}:\n\n{clip(clean(body), args.comment_bytes)}\n"
        if len(item.encode()) > budget:
            break
        shown.insert(0, item)
        budget -= len(item.encode())
    review_block = (f"\n### Owner review comments since the last push ({data['head_commit_date']}): {len(shown)}\n"
                    + ("".join(shown) if shown else "\nNone; work from the /oc fix instruction.\n"))

    with tempfile.TemporaryDirectory() as td:
        issue_ctx, spec_id, spec_bytes = issue_context(args, data, facts["issue_number"], Path(td))

    ctx = f"{head}{files_block}{review_block}\n{FIX_END}\n\n{issue_ctx}"
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "fix-context.md").write_text(ctx, encoding="utf-8")
    spec_sha = "none"
    if spec_bytes is not None:  # exact approved spec; agent-fix restores factory/specs/issue-<N>.md from it
        (out / "spec.md").write_bytes(spec_bytes)
        spec_sha = hashlib.sha256(spec_bytes).hexdigest()
    meta = {**facts, "since": data["head_commit_date"], "owner_comments": str(len(shown)),
            "spec_comment_id": spec_id, "spec_sha256": spec_sha, "context_bytes": str(len(ctx.encode()))}
    (out / "fix-meta.txt").write_text("".join(f"{k}={v}\n" for k, v in meta.items()), encoding="utf-8")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            for k in ("head_sha", "head_ref", "issue_number"):
                fh.write(f"{k}={facts[k]}\n")
    print(f"build-fix-context: PR #{n} {facts['head_ref']} @ {sha[:12]}; {len(shown)} owner comment(s) "
          f"since {data['head_commit_date']}; spec {spec_id}; {len(ctx.encode())} bytes")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(f"- Fix context: PR #{n}, {len(shown)} owner comment(s), spec {spec_id}\n")
    return 0




# --- spec seed ---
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


def die_seed(msg: str, code: int = 1) -> None:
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


def main_seed() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--context", required=True, help="issue-context.md from build-context")
    ap.add_argument("--repo-root", default=".", type=Path)
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    args = ap.parse_args()
    ctx_path = Path(args.context)
    if not ctx_path.is_file():
        die_seed(f"missing context file {ctx_path}")
    repo = args.repo_root.resolve()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    context = ctx_path.read_text(encoding="utf-8", errors="replace")
    seed, paths = build_seed(repo, context, args.max_bytes)
    (args.out_dir / "spec-seed.md").write_text(seed, encoding="utf-8")
    meta = {"bytes": len(seed.encode()), "files": len(paths), "paths": paths}
    (args.out_dir / "spec-seed-meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"spec-seed: {meta['bytes']} bytes, {meta['files']} excerpt(s)")
    return 0




def dispatch_entry(mode: str | None = None) -> int:
    if mode is None:
        name = Path(sys.argv[0]).name
        if "build-fix-context" in name:
            mode = "fix"
        elif "spec-seed-context" in name:
            mode = "seed"
        else:
            mode = "issue"
    if mode == "fix":
        return main_fix()
    if mode == "seed":
        return main_seed()
    return main_issue()


if __name__ == "__main__":
    sys.exit(dispatch_entry())
