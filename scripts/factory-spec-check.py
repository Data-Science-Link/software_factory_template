#!/usr/bin/env python3
"""Validate a factory spec (single checker for the 5-section contract).

Exit 0 when valid; exit 1 and print one miss per line on stderr when not.
Checks front matter, exactly five ## sections in order (Goal, Files, Acceptance Criteria,
Verification, Out of Scope), Files path policy, and Verification shell safety.
Approved legacy multi-section specs under factory/specs/ are grandfathered (#393).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def resolve_product_repo_root(explicit: Path | None = None) -> Path:
    """Product checkout for tracked factory/specs/ (template scripts may run elsewhere)."""
    if explicit is not None:
        return explicit.resolve()
    gw = os.environ.get("GITHUB_WORKSPACE", "").strip()
    if gw:
        p = Path(gw)
        if p.is_dir():
            return p.resolve()
    return ROOT


if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from factory_spec_front_matter import (  # noqa: E402
    duplicate_scalar_keys,
    normalize_front_matter_raw,
    parse_front_matter_raw,
    split_front_matter as _split_spec_front_matter,
)

ARTIFACT_SCAN = HERE / "opencode-artifact-scan.sh"
SPEC_MARKER = "<!-- factory-spec v1 -->"
PATH_IN_BACKTICKS = re.compile(r"`([^`]+)`")

Mode = Literal["template", "product"]

FILES_HEADING = "Files"
VERIFICATION_HEADING = "Verification"

FIVE_SECTIONS = (
    "Goal",
    "Files",
    "Acceptance Criteria",
    "Verification",
    "Out of Scope",
)
# Pre-#393 layouts always included these; partial five-section drafts are not grandfathered.
LEGACY_SECTION_MARKERS = frozenset(
    {
        "Outcome",
        "Context",
        "Scope",
        "Bad inputs and edge cases",
        "Worker prompt",
        "Classification",
        "Cost forecast",
        "Manual steps for Michael",
        "Dependencies",
        "Design / approach",
    }
)

COMPLEXITY_SET = frozenset({"simple", "standard", "complex"})
RISK_SET = frozenset({"trivial", "normal", "high"})
STATUS_SET = frozenset({"draft", "approved", "superseded"})
WORK_TYPE_SET = frozenset({"code", "docs", "spec", "review", "data"})
DRAFTED_BY_SET = frozenset({"grok-bot", "oc-spec-run"})

REQUIRED_FM_KEYS = [
    "spec_version",
    "title",
    "status",
    "complexity",
    "complexity_reason",
    "risk",
    "work_type",
    "model",
    "model_reason",
    "budget_cap_usd",
    "price_table_version",
    "approved_by",
    "approved_at",
    "drafted_by",
]

OPTIONAL_FM_KEYS = (
    "predicted_tokens_in",
    "predicted_tokens_cached",
    "predicted_tokens_out",
    "predicted_cost_usd",
    "over_target_approved_by",
)

MASK_PIPE_RE = re.compile(
    r"\|\s*(head|tail|sed|grep|awk)\b",
    re.IGNORECASE,
)
PYTEST_DBT_MASK_RE = re.compile(
    r"(?:^|[;&|\s])(pytest\b|dbt\b)[^\n]*(?:\|\||;\s*true\b|\|\s*:\s*$)",
    re.IGNORECASE | re.MULTILINE,
)

SECURITY_PATH_HINTS = re.compile(
    r"(^|/)(\.github/workflows/|requirements-factory\.txt|opencode\.json|"
    r"\.factory/(actions-security|models)\.yaml|factory/budget\.yml)",
    re.IGNORECASE,
)

# Concrete repo path: relative, no globs, no parent refs, no spaces.
CONCRETE_PATH_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._/-]*$")
PLACEHOLDER_PATH_RE = re.compile(
    r"(^|/)(tbd|todo|xxx|placeholder|\.\.\.)(/|$)|[<>]|^\.\./|/\.\./",
    re.IGNORECASE,
)
ABSENCE_HINT_RE = re.compile(
    r"no matches?|absent|absence|must not|should not|does not contain|"
    r"not present|finds nothing|no leftover|gone|removed",
    re.IGNORECASE,
)
RG_GREP_CMD_RE = re.compile(
    r"(?:^|[;&|]\s*|&&\s*|\|\|\s*)(!\s*)?(?:command\s+)?(rg|grep|egrep|fgrep)\b"
)
RESCUE_RE = re.compile(r"\|\|\s*(?:true|:|exit\s+0)\b")
PATH_TOKEN_RE = re.compile(
    r"(?<![\w./-])((?:[\w.-]+/)+[\w./-]+|[\w.-]+\.(?:md|py|sh|yml|yaml|json|txt|toml|cfg|ini))"
)
SKIP_PATH_PREFIXES = ("http://", "https://", "git@", "origin/", "HEAD")


@dataclass
class LintResult:
    path: str
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def strip_comment_wrapper(text: str) -> str:
    """Drop any comment-body text before the factory-spec marker (#59)."""
    no_bom = text.lstrip("\ufeff")
    idx = no_bom.find(SPEC_MARKER)
    if idx == -1:
        return no_bom
    rest = no_bom[idx + len(SPEC_MARKER) :].lstrip("\n")
    return rest


def strip_test_directive(text: str) -> str:
    lines = text.splitlines(keepends=True)
    while lines and re.match(r"^#\s*spec-check-expect:", lines[0]):
        lines.pop(0)
    return "".join(lines)


def load_body(path: Path) -> str:
    return strip_comment_wrapper(strip_test_directive(path.read_text(encoding="utf-8")))


def strip_marker(text: str) -> str:
    return strip_comment_wrapper(text)


def is_spec_template_file(source: Path | None) -> bool:
    if source is None:
        return False
    try:
        source.resolve().relative_to(ROOT / ".factory" / "templates")
    except ValueError:
        return False
    return source.name == "spec.md"


def _git_tracked_spec_relpath(rel: Path, repo_root: Path) -> bool:
    r = subprocess.run(
        ["git", "ls-files", "--error-unmatch", str(rel)],
        cwd=repo_root,
        capture_output=True,
        text=True,
    )
    return r.returncode == 0


def is_tracked_factory_spec_path(
    source: Path | None,
    repo_root: Path,
    fm: dict[str, Any] | None = None,
) -> bool:
    root = resolve_product_repo_root(repo_root)
    if source is not None:
        try:
            rel = source.resolve().relative_to(root)
        except ValueError:
            rel = None
        if rel is not None:
            if (
                len(rel.parts) >= 3
                and rel.parts[0] == "factory"
                and rel.parts[1] == "specs"
            ):
                return _git_tracked_spec_relpath(rel, root)
            return False
    issue = fm.get("issue") if fm else None
    if issue is None:
        return False
    rel = Path("factory") / "specs" / f"issue-{issue}.md"
    return _git_tracked_spec_relpath(rel, root)


def is_grandfathered_approved_spec(
    fm: dict[str, Any] | None,
    body: str,
    source: Path | None,
    repo_root: Path,
) -> bool:
    """Approved legacy multi-section specs committed under factory/specs/ only (#393).

    Grandfathering relaxes section order/count only; all safety checks still run.
    """
    if fm is None or fm.get("status") != "approved":
        return False
    if not is_tracked_factory_spec_path(source, repo_root, fm):
        return False
    headings = extract_headings(body)
    if headings == list(FIVE_SECTIONS):
        return False
    if not headings:
        return False
    return any(h in LEGACY_SECTION_MARKERS for h in headings)


def raw_front_matter(text: str) -> str | None:
    body_start = text.lstrip()
    if not body_start.startswith("---"):
        return None
    parts = body_start.split("---", 2)
    return parts[1] if len(parts) >= 3 else None


def check_escaped_quotes(raw: str | None, result: LintResult) -> None:
    if raw is None:
        return
    for n, line in enumerate(raw.split("\n")[1:], start=1):
        if '\\"' in line:
            result.errors.append(
                f"front matter line {n} has an escaped quote (\\\"); copy the spec exactly "
                "and use plain or single-quoted values"
            )


def split_spec_document(text: str) -> tuple[dict[str, Any] | None, str, str | None]:
    """Return (front_matter, body, raw_fm_between_dashes)."""
    return _split_spec_front_matter(text.lstrip(), incomplete_marker=True)


def extract_headings(markdown: str) -> list[str]:
    return [
        m.group(1).strip()
        for line in markdown.splitlines()
        if (m := re.match(r"^##\s+(.+?)\s*$", line))
    ]


def section(markdown: str, heading: str) -> str:
    m = re.search(
        rf"^##[ \t]+{re.escape(heading)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)",
        markdown,
        re.M | re.S,
    )
    return m.group(1) if m else ""


def verification_bash_block(markdown: str) -> str:
    sec = section(markdown, VERIFICATION_HEADING)
    if not sec.strip():
        return ""
    lines = sec.splitlines()
    open_fence = False
    collected: list[str] = []
    for line in lines:
        if not open_fence and re.match(r"^```(bash|sh)\s*$", line):
            open_fence = True
            continue
        if open_fence and re.match(r"^```\s*$", line):
            break
        if open_fence:
            collected.append(line)
    return "\n".join(collected)


def files_line_intent(line: str) -> str:
    low = line.lower()
    if re.search(r"\b(read\b|read-first)", low) and not re.search(
        r"\b(create|add|new)\b", low
    ):
        return "read"
    if re.search(r"\b(create|add|new)\b", low):
        return "create"
    if re.search(r"\b(edit|change|modify|update)\b", low):
        return "modify"
    return "read"


def files_section_paths(files_md: str) -> list[tuple[str, str]]:
    paths: list[tuple[str, str]] = []
    for line in files_md.splitlines():
        found = PATH_IN_BACKTICKS.findall(line)
        if not found:
            continue
        intent = files_line_intent(line)
        for raw in found:
            p = raw.strip()
            if not p or "*" in p or "?" in p or "..." in p:
                continue
            paths.append((intent, p))
    return paths


def load_protected_scripts() -> frozenset[str]:
    r = subprocess.run(
        ["bash", str(ARTIFACT_SCAN), "--list-protected"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if r.returncode != 0:
        return frozenset()
    return frozenset(line.strip() for line in r.stdout.splitlines() if line.strip())


def resolve_mode(mode_arg: str) -> Mode:
    if mode_arg in ("template", "product"):
        return mode_arg  # type: ignore[return-value]
    mode_file = ROOT / ".factory" / "mode.yml"
    if mode_file.is_file():
        try:
            data = yaml.safe_load(mode_file.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            return "template"
        if isinstance(data, dict):
            m = data.get("mode")
            if m in ("template", "product"):
                return m  # type: ignore[return-value]
    return "template"


def check_front_matter(fm: dict[str, Any] | None, raw_fm: str | None, result: LintResult) -> None:
    if fm is None:
        result.errors.append("missing YAML front matter (must start with ---)")
        return
    if "__fm_incomplete__" in fm:
        result.errors.append("incomplete YAML front matter (missing closing --- delimiter)")
        return
    if "__yaml_error__" in fm:
        result.errors.append(f"invalid YAML front matter: {fm['__yaml_error__']}")
        return

    if raw_fm:
        for key in duplicate_scalar_keys(raw_fm):
            result.errors.append(f"duplicate front matter key: {key}")

    for key in REQUIRED_FM_KEYS:
        if key not in fm and key != "issue":
            result.errors.append(f"front matter missing field: {key}")
    if "issue" not in fm and "issues" not in fm:
        result.errors.append("front matter must include issue or issues")

    if fm.get("spec_version") != 1:
        result.errors.append("front matter spec_version must be 1")

    if fm.get("status") == "approved":
        at = fm.get("approved_at")
        if at is None or (isinstance(at, str) and not at.strip()):
            result.errors.append("front matter approved_at is required when status is approved")

    for field_name, allowed in (
        ("complexity", COMPLEXITY_SET),
        ("risk", RISK_SET),
        ("status", STATUS_SET),
        ("work_type", WORK_TYPE_SET),
        ("drafted_by", DRAFTED_BY_SET),
    ):
        val = fm.get(field_name)
        if val is not None and val not in allowed:
            result.errors.append(
                f"front matter {field_name} must be one of {sorted(allowed)} (got {val!r})"
            )

    complexity = fm.get("complexity")
    risk = fm.get("risk")
    if str(complexity) in RISK_SET:
        result.errors.append("complexity must use simple|standard|complex, not risk words")
    if str(risk) in COMPLEXITY_SET:
        result.errors.append("risk must use trivial|normal|high, not complexity words")

    title = fm.get("title")
    if title is not None and not str(title).strip():
        result.errors.append("front matter title must be non-empty")


def heading_present(headings: list[str], *labels: str) -> str | None:
    for label in labels:
        if label in headings:
            return label
    return None


def check_sections(
    body: str,
    result: LintResult,
    *,
    grandfather: bool = False,
    template_file: bool = False,
) -> None:
    headings = extract_headings(body)
    if grandfather:
        if not headings:
            result.errors.append("no ## headings found in spec body")
        return

    if headings != list(FIVE_SECTIONS):
        if len(headings) != len(FIVE_SECTIONS):
            result.errors.append(
                f"spec must have exactly {len(FIVE_SECTIONS)} sections in order: "
                + ", ".join(FIVE_SECTIONS)
                + f" (got {len(headings)} heading(s))"
            )
        else:
            for i, (got, want) in enumerate(zip(headings, FIVE_SECTIONS, strict=False)):
                if got != want:
                    result.errors.append(
                        f"section {i + 1} must be ## {want}, got ## {got}"
                    )
        return

    if template_file:
        return
    for label in FIVE_SECTIONS:
        if not re.search(r"\S", section(body, label)):
            result.errors.append(f"{label} section is empty")


def files_section_raw_paths(files_md: str) -> list[str]:
    paths: list[str] = []
    for line in files_md.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        found = PATH_IN_BACKTICKS.findall(line)
        if found:
            paths.extend(p.strip() for p in found if p.strip())
            continue
        if stripped.startswith(("-", "*")):
            paths.append("")
    return paths


def is_concrete_repo_path(path: str) -> bool:
    if not path or path.startswith("/") or path.startswith("~"):
        return False
    if "*" in path or "?" in path or "..." in path or " " in path:
        return False
    if PLACEHOLDER_PATH_RE.search(path):
        return False
    return bool(CONCRETE_PATH_RE.match(path))


def check_files_concrete(body: str, result: LintResult) -> None:
    files_md = section(body, FILES_HEADING)
    if not files_md.strip():
        return
    raw = files_section_raw_paths(files_md)
    bullets = [
        ln for ln in files_md.splitlines() if ln.strip().startswith(("-", "*"))
    ]
    if bullets and not any(raw):
        result.errors.append("## Files lists no concrete repository paths")
        return
    if not raw:
        return
    for path in raw:
        if not path:
            result.errors.append("## Files has a bullet with no concrete repository path")
            continue
        if not is_concrete_repo_path(path):
            result.errors.append(
                f"## Files path is not a concrete repository path: {path!r}"
            )


def verification_commands(block: str) -> list[tuple[int, str]]:
    cmds: list[tuple[int, str]] = []
    for n, line in enumerate(block.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        cmds.append((n, stripped))
    return cmds


def check_verification_parseable(body: str, result: LintResult) -> None:
    block = verification_bash_block(body)
    if not block.strip():
        return
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8") as fh:
        fh.write(block)
        if not block.endswith("\n"):
            fh.write("\n")
        path = fh.name
    try:
        r = subprocess.run(
            ["bash", "-n", path],
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        Path(path).unlink(missing_ok=True)
    if r.returncode != 0:
        detail = (r.stderr or r.stdout or "bash -n failed").strip().splitlines()
        msg = detail[-1] if detail else "bash -n failed"
        result.errors.append(f"## Verification commands are not parseable shell: {msg}")


def command_handles_rg_exit(line: str) -> bool:
    stripped = line.lstrip()
    if stripped.startswith(("if ", "elif ", "while ", "until ")):
        return True
    if stripped.startswith("!"):
        return True
    if RESCUE_RE.search(line):
        return True
    return False


def check_verification_absence_rg(body: str, result: LintResult) -> None:
    sec = section(body, VERIFICATION_HEADING)
    block = verification_bash_block(body)
    if not block.strip():
        return
    absence = bool(ABSENCE_HINT_RE.search(sec))
    for n, line in verification_commands(block):
        line_absence = absence or bool(ABSENCE_HINT_RE.search(line))
        if not line_absence:
            continue
        match = RG_GREP_CMD_RE.search(line)
        if not match:
            continue
        if match.group(1) or command_handles_rg_exit(line):
            continue
        result.errors.append(
            f"## Verification line {n} uses bare {match.group(2)} to assert absence "
            f"({line!r}); rg/grep exit 1 on no match. Wrap with ! or || true"
        )


def listed_files_set(body: str) -> set[str]:
    return {p for p in files_section_raw_paths(section(body, FILES_HEADING)) if p}


def looks_like_repo_path(token: str) -> bool:
    if not token or token.startswith(SKIP_PATH_PREFIXES):
        return False
    if token.startswith("-") or "$" in token or token in {".", ".."}:
        return False
    if token.startswith("/"):
        return True
    return "/" in token or bool(re.search(r"\.[A-Za-z0-9]+$", token))


def verification_path_from_token(token: str) -> str:
    """Turn a shell/grep path token into a repo-relative path for existence checks (#404)."""
    return token.replace(r"\.", ".").lstrip("\\").rstrip(".,;:)")


def line_for_path_tokens(line: str) -> str:
    """Drop grep/sed-style \\. escapes so PATH_TOKEN_RE sees real path segments (#404)."""
    return line.replace(r"\.", ".")


def _runner_abs_roots() -> tuple[str, ...]:
    roots: list[str] = ["/home/runner"]
    gw = os.environ.get("GITHUB_WORKSPACE", "").strip()
    if gw.startswith("/"):
        roots.append(gw.rstrip("/"))
    return tuple(dict.fromkeys(roots))


def check_verification_absolute_paths(body: str, result: LintResult) -> None:
    block = verification_bash_block(body)
    if not block.strip():
        return
    roots = _runner_abs_roots()
    for n, line in verification_commands(block):
        stripped = line.strip()
        cd_match = re.match(r"^\s*cd\s+(/[^\s;&|]+)", stripped)
        if cd_match:
            result.errors.append(
                f"## Verification line {n} uses absolute cd {cd_match.group(1)!r}; "
                "commands run from the repo root — use relative paths only"
            )
        for token in PATH_TOKEN_RE.findall(line_for_path_tokens(line)):
            path = verification_path_from_token(token)
            if not path.startswith("/"):
                continue
            for root in roots:
                if path == root or path.startswith(root + "/"):
                    result.errors.append(
                        f"## Verification line {n} uses CI-only absolute path {path!r}; "
                        "use repo-relative paths (the harness runs in a scratch copy as user ocverify)"
                    )
                    break


def check_verification_paths(body: str, result: LintResult, repo_root: Path) -> None:
    block = verification_bash_block(body)
    if not block.strip():
        return
    allowed = listed_files_set(body)
    seen: set[str] = set()
    for n, line in verification_commands(block):
        for token in PATH_TOKEN_RE.findall(line_for_path_tokens(line)):
            path = verification_path_from_token(token)
            if path in seen or not looks_like_repo_path(path):
                continue
            seen.add(path)
            if path in allowed:
                continue
            candidate = repo_root / path
            if candidate.exists():
                continue
            result.errors.append(
                f"## Verification line {n} references {path!r}, which is not in the "
                "repo or the ## Files list"
            )


def block_has_pipefail(block: str) -> bool:
    return bool(re.search(r"\bpipefail\b", block))


def check_verification_safety(body: str, result: LintResult) -> None:
    block = verification_bash_block(body)
    if not block.strip():
        return
    has_pf = block_has_pipefail(block)
    for n, line in enumerate(block.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if MASK_PIPE_RE.search(line):
            if not has_pf:
                result.errors.append(
                    f"verification masks output with a pipe on line {n} "
                    f"({stripped!r}) without pipefail in the bash block"
                )
            else:
                result.errors.append(
                    f"verification must not pipe test output through "
                    f"head/tail/sed/grep/awk (line {n}: {stripped!r})"
                )
    if PYTEST_DBT_MASK_RE.search(block):
        result.errors.append(
            "verification pytest/dbt command may mask a non-zero exit (|| true, ; true, or similar)"
        )
    if re.search(r"(?:^|[;&|\s])(pytest|dbt)\b", block, re.I) and not has_pf:
        if "|" in block and MASK_PIPE_RE.search(block):
            pass  # already reported
        elif re.search(r"\|\s*grep\b", block, re.I):
            result.errors.append(
                "verification runs pytest/dbt in a pipeline without pipefail in the bash block"
            )


def check_path_policy(
    body: str,
    mode: Mode,
    result: LintResult,
    base_scripts: Path | None,
) -> None:
    base_args = ["--base-scripts", str(base_scripts)] if base_scripts else []
    for intent, path in files_section_paths(section(body, FILES_HEADING)):
        if mode == "product" and path.startswith("scripts/") and intent in (
            "create",
            "modify",
        ):
            result.errors.append(
                f"spec Files path policy (product mode): workers must not list scripts/ "
                f"paths ({path!r}); factory scripts belong in the template repo"
            )
            continue
        r = subprocess.run(
            [
                "bash",
                str(ARTIFACT_SCAN),
                *base_args,
                "--check-spec-path",
                intent,
                path,
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if r.returncode == 0:
            continue
        msg = (r.stderr or r.stdout or "").strip()
        line = msg.splitlines()[-1] if msg else ""
        if line.startswith("spec Files path policy:"):
            result.errors.append(line)
        else:
            result.errors.append(f"spec Files path policy: {path} ({line or 'blocked'})")


def issue_body_from_context(context: str | None) -> str:
    """Extract the issue body section from issue-context.md (harness-built context)."""
    if not context:
        return ""
    lines = context.splitlines()
    in_body = False
    parts: list[str] = []
    for line in lines:
        if line.strip() == "### Issue body":
            in_body = True
            continue
        if in_body:
            if line.startswith("## ") and not line.startswith("###"):
                break
            parts.append(line)
    return "\n".join(parts).strip()


def issue_verification_requirements(issue_body: str) -> list[str]:
    """Tokens the issue explicitly ties to Verification (fixtures, tests, named replay)."""
    if not issue_body:
        return []
    low = issue_body.lower()
    if "fixture" not in low and "verification:" not in low:
        return []
    reqs: list[str] = []
    for line in issue_body.splitlines():
        if "fixture" in line.lower():
            for m in re.finditer(r"#(\d+)", line):
                num = m.group(1)
                reqs.extend((num, f"#{num}"))
    for m in re.finditer(r"`(tests/[^\s`]+)`|(tests/[\w./-]+\.py)\b", issue_body):
        path = (m.group(1) or m.group(2) or "").strip()
        if path:
            reqs.append(path)
    vm = re.search(r"verification:\s*([^\n]+)", issue_body, re.I)
    if vm:
        clause = vm.group(1)
        for m in re.finditer(r"#(\d+)", clause):
            num = m.group(1)
            reqs.extend((num, f"#{num}"))
        for m in re.finditer(r"tests/[\w./-]+\.py", clause):
            reqs.append(m.group(0))
        if re.search(r"\bsnapshot\b", clause, re.I):
            reqs.append("snapshot")
        dec = re.search(r"dec(?:ember)?\s*(\d{1,2})", clause, re.I)
        if dec:
            reqs.append(f"dec {dec.group(1)}".lower())
    seen: set[str] = set()
    out: list[str] = []
    for r in reqs:
        key = r.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def check_issue_grounded_verification(
    issue_body: str, spec_body: str, result: LintResult
) -> None:
    reqs = issue_verification_requirements(issue_body)
    if not reqs:
        return
    ver = section(spec_body, VERIFICATION_HEADING)
    ver_low = ver.lower()
    missing: list[str] = []
    for req in reqs:
        if req.startswith("tests/"):
            if req not in ver:
                missing.append(req)
            continue
        if req.startswith("#"):
            if req not in ver and req[1:] not in ver:
                missing.append(req)
            continue
        if req.lower() not in ver_low:
            missing.append(req)
    if missing:
        result.errors.append(
            "## Verification must exercise what the issue names; missing in ## Verification: "
            + ", ".join(missing)
        )


def check_sanity(
    body: str,
    fm: dict[str, Any] | None,
    protected: frozenset[str],
    result: LintResult,
) -> None:
    if fm is None or "__yaml_error__" in fm:
        return
    paths = [p for _, p in files_section_paths(section(body, FILES_HEADING))]
    if fm.get("complexity") == "simple" and len(paths) > 5:
        result.warnings.append(
            f"complexity is simple but ## Files lists {len(paths)} paths (>5)"
        )
    if fm.get("risk") == "trivial":
        for p in paths:
            if p in protected:
                result.warnings.append(
                    f"risk is trivial but ## Files touches protected spend/security script: {p}"
                )
            elif SECURITY_PATH_HINTS.search(p):
                result.warnings.append(
                    f"risk is trivial but ## Files touches a security/spend-sensitive path: {p}"
                )


def lint_text(
    text: str,
    *,
    source: Path | None,
    mode: Mode,
    base_scripts: Path | None,
    protected: frozenset[str],
    repo_root: Path | None = None,
    issue_body: str | None = None,
) -> LintResult:
    result = LintResult(path=str(source or "<text>"))
    stripped = strip_marker(text)
    if is_spec_template_file(source):
        fm, body, raw_fm = None, stripped.lstrip(), None
    else:
        check_escaped_quotes(raw_front_matter(stripped), result)
        fm, body, raw_fm = split_spec_document(stripped)
        check_front_matter(fm, raw_fm, result)
    fm_ok = (
        fm
        if fm and "__yaml_error__" not in fm and "__fm_incomplete__" not in fm
        else None
    )
    grandfather = is_grandfathered_approved_spec(
        fm_ok, body, source, resolve_product_repo_root(repo_root)
    )
    template_file = is_spec_template_file(source)
    check_sections(
        body,
        result,
        grandfather=grandfather,
        template_file=template_file,
    )
    headings = extract_headings(body)
    files_heading = heading_present(headings, FILES_HEADING, "Files")
    verify_heading = heading_present(
        headings, VERIFICATION_HEADING, "Verification"
    )
    if files_heading and not template_file:
        check_files_concrete(body, result)
        check_path_policy(body, mode, result, base_scripts)
    if verify_heading and not template_file and not any(
        e.startswith("Verification section is empty")
        or e.startswith("missing required section heading: Verification")
        for e in result.errors
    ):
        check_verification_safety(body, result)
        check_verification_parseable(body, result)
        check_verification_absence_rg(body, result)
        check_verification_absolute_paths(body, result)
        check_verification_paths(body, result, resolve_product_repo_root(repo_root))
        if issue_body:
            check_issue_grounded_verification(issue_body, body, result)
    check_sanity(body, fm_ok, protected, result)
    return result


def validate_text(
    text: str,
    base_scripts: Path | None = None,
    source: Path | None = None,
    mode: str = "auto",
    repo_root: Path | None = None,
    issue_body: str | None = None,
) -> list[str]:
    protected = load_protected_scripts()
    result = lint_text(
        text,
        source=source,
        mode=resolve_mode(mode),  # type: ignore[arg-type]
        base_scripts=base_scripts,
        protected=protected,
        repo_root=resolve_product_repo_root(repo_root),
        issue_body=issue_body,
    )
    return result.errors


def split_front_matter(text: str) -> tuple[dict[str, Any] | None, str]:
    fm, body, _ = _split_spec_front_matter(strip_comment_wrapper(text))
    if fm is not None and "__fm_incomplete__" in fm:
        return None, text
    return fm, body


def load_file(path: Path) -> tuple[str | None, str | None]:
    try:
        return path.read_text(encoding="utf-8"), None
    except UnicodeDecodeError:
        return None, "spec file is not valid UTF-8 (binary or wrong encoding)"


def emit_human(results: list[LintResult]) -> None:
    for res in results:
        if res.ok and not res.warnings:
            print(f"OK {res.path}")
            continue
        print(f"LINT {res.path}", file=sys.stderr)
        for err in res.errors:
            print(f"  error: {err}", file=sys.stderr)
        for warn in res.warnings:
            print(f"  warning: {warn}", file=sys.stderr)


def emit_json(results: list[LintResult]) -> None:
    payload = {
      "results": [
          {
              "path": r.path,
              "ok": r.ok,
              "errors": r.errors,
              "warnings": r.warnings,
          }
          for r in results
      ],
      "summary": {
          "files": len(results),
          "failed": sum(1 for r in results if not r.ok),
          "warnings": sum(len(r.warnings) for r in results),
      },
    }
    print(json.dumps(payload, indent=2, sort_keys=True))


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a factory spec markdown file.")
    parser.add_argument("paths", type=Path, nargs="+", help="Spec file(s)")
    parser.add_argument(
        "--mode",
        choices=("template", "product", "auto"),
        default="auto",
        help="template vs product path policy (auto reads .factory/mode.yml)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON results on stdout")
    parser.add_argument(
        "--strict",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Exit 1 when any file has errors (default: true)",
    )
    parser.add_argument(
        "--base-scripts",
        type=Path,
        help="File listing scripts/ on the base branch (same as factory-spec-check)",
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Product repo root for Verification paths and factory/specs/ tracking "
        "(default: GITHUB_WORKSPACE or this repo)",
    )
    args = parser.parse_args()

    if not args.paths:
        print("need at least one spec path", file=sys.stderr)
        return 2

    if args.base_scripts is not None and not args.base_scripts.is_file():
        print(f"not a file: {args.base_scripts}", file=sys.stderr)
        return 2

    mode = resolve_mode(args.mode)
    protected = load_protected_scripts()
    repo_root = resolve_product_repo_root(args.repo_root)
    results: list[LintResult] = []

    for path in args.paths:
        if not path.is_file():
            results.append(
                LintResult(path=str(path), errors=[f"not a file: {path}"])
            )
            continue
        text, read_err = load_file(path)
        if read_err:
            results.append(LintResult(path=str(path.resolve()), errors=[read_err]))
            continue
        body_text = strip_test_directive(text)  # type: ignore[arg-type]
        results.append(
            lint_text(
                strip_comment_wrapper(body_text),
                source=path,
                mode=mode,
                base_scripts=args.base_scripts,
                protected=protected,
                repo_root=repo_root,
            )
        )

    if args.json:
        emit_json(results)
    else:
        emit_human(results)

    has_errors = any(not r.ok for r in results)
    if has_errors and args.strict:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())