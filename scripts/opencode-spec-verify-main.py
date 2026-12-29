#!/usr/bin/env python3
"""Run a draft spec's Verification block on the current main tree (#382).

Script only: invoked from opencode-spec-draft.py at spec-draft time for work_type: code.
Reuses scripts/opencode-verify.sh (same uv/pip venv as build verify). Classifies whether
the block fails on main with a real assertion vs passes (bad) vs invalid harness errors.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

INVALID_HINTS = (
    "command not found",
    "syntax error",
    "syntaxerror",
    "no tests ran",
    "collected 0 items",
    "pytest: error",
    "error: not found",
    "errors during collection",
    "file or directory not found",
    "usage error",
    "no module named pytest",
    "not run (",
    "not enough time left",
)
INVALID_EXIT_RE = re.compile(
    r"exit (?:127|2)\b|exit 4\b|exit 5\b",
    re.I,
)


def section(spec: str, heading: str) -> str:
    m = re.search(rf"^##[ \t]+{re.escape(heading)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)", spec, re.M | re.S)
    return m.group(1) if m else ""


def fix_expected_lines_in_verification(spec: str) -> tuple[str, bool]:
    """Move prose lines starting with Expected: out of the bash fence (common #360 lint cause)."""
    ver = section(spec, "Verification")
    if not ver.strip():
        return spec, False
    block = re.search(r"^```(bash|sh)[ \t]*\n(.*?)^```[ \t]*$", ver, re.M | re.S)
    if not block:
        return spec, False
    lang = block.group(1)
    body_lines = block.group(2).splitlines()
    kept, moved = [], []
    for line in body_lines:
        if re.match(r"^\s*Expected:", line):
            moved.append(line.strip())
        else:
            kept.append(line)
    if not moved:
        return spec, False
    new_inner = "\n".join(kept).rstrip("\n")
    moved_text = "\n".join(moved)
    old_fence = f"```{lang}\n{block.group(2)}```"
    new_fence = f"```{lang}\n{new_inner}\n```\n{moved_text}"
    ver_new = ver.replace(old_fence, new_fence, 1)
    start = spec.find("## Verification")
    if start == -1:
        return spec, False
    end = spec.find("\n## ", start + 3)
    if end == -1:
        tail = spec[start:]
        head = spec[:start]
    else:
        tail = spec[end + 1 :]
        head = spec[:start]
    mid = ver_new if ver_new.startswith("##") else "## Verification\n" + ver_new
    return head + mid + ("\n" if not mid.endswith("\n") else "") + tail, True


def run_verify_on_main(spec_text: str, base: Path, timeout_s: int = 180) -> tuple[bool, str]:
    """Run verify with an empty patch. Returns (ran_ok, evidence_text)."""
    base = base.resolve()
    if not (base / ".git").exists():
        return False, "verify on main: base is not a git checkout"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as sf:
        sf.write(spec_text)
        spec_path = sf.name
    out = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False).name
    empty_patch = tempfile.NamedTemporaryFile("w", delete=False).name
    try:
        env = os.environ.copy()
        env.setdefault("OC_VERIFY_MIN_TIMEOUT", "5")
        r = subprocess.run(
            [
                "bash",
                str(HERE / "opencode-verify.sh"),
                "--spec",
                spec_path,
                "--base",
                str(base),
                "--patch",
                empty_patch,
                "--out",
                out,
                "--timeout",
                str(timeout_s),
            ],
            capture_output=True,
            text=True,
            env=env,
            cwd=ROOT,
        )
        evidence = Path(out).read_text(encoding="utf-8", errors="replace") if Path(out).is_file() else ""
        if not evidence and r.stderr:
            evidence = r.stderr
        if not evidence and r.stdout:
            evidence = r.stdout
        return r.returncode == 0 and bool(evidence.strip()), evidence
    finally:
        for p in (spec_path, out, empty_patch):
            Path(p).unlink(missing_ok=True)


def _invalid_failure(evidence: str) -> str:
    low = evidence.lower()
    for hint in INVALID_HINTS:
        if hint.lower() in low:
            return hint
    m = INVALID_EXIT_RE.search(evidence)
    if m:
        return m.group(0)
    if "FAILED line" in evidence:
        for line in evidence.splitlines():
            if line.startswith("  FAILED ") and INVALID_EXIT_RE.search(line):
                return line.strip()
    return ""


def classify_verify_main(evidence: str, work_type: str) -> tuple[str, str]:
    """Return (verification_fails_on_main, harness_error).

    verification_fails_on_main: true | false | skipped
    harness_error: non-empty when the draft must be refused/repaired for a bad Verification block.
    """
    wt = (work_type or "").strip().lower()
    if wt == "docs":
        return "skipped", ""
    if wt != "code":
        return "skipped", ""

    if not evidence.strip():
        return "skipped", "Verification on main did not run (no evidence from opencode-verify.sh)"

    if "PASS: every command exited 0" in evidence:
        return "false", (
            "Verification passed on current main (exit 0); it must contain assertions that fail "
            "before the fix and pass after"
        )

    invalid = _invalid_failure(evidence)
    if invalid:
        excerpt = evidence.strip()
        if len(excerpt) > 2400:
            excerpt = excerpt[:1200] + "\n...(output truncated)...\n" + excerpt[-800:]
        return "false", (
            "Verification on main failed for a harness reason (not a failing assertion), "
            f"e.g. {invalid}. Fix the bash block or tests. Harness output:\n{excerpt}"
        )

    if "FAIL:" in evidence or "FAILED line" in evidence or "exited non-zero" in evidence:
        return "true", ""

    return "false", (
        "Could not classify Verification on main; treat as invalid. Output:\n"
        + evidence.strip()[:2000]
    )


def check_verify_main(spec_text: str, work_type: str, base: Path, timeout_s: int = 180) -> tuple[str, str]:
    """Run verify on main when work_type is code; return (flag, optional problem line)."""
    wt = (work_type or "").strip().lower()
    if wt != "code":
        return "skipped", ""
    ran, evidence = run_verify_on_main(spec_text, base, timeout_s=timeout_s)
    if not ran:
        return "skipped", err or evidence or "Verification on main did not run"
    return classify_verify_main(evidence, work_type)


def main() -> int:
    ap = __import__("argparse").ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("spec")
    ap.add_argument("--base", type=Path, default=ROOT)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--work-type", default="")
    args = ap.parse_args()
    text = Path(args.spec).read_text(encoding="utf-8")
    wt = args.work_type
    if not wt:
        import yaml

        lines = text.splitlines()
        if lines and lines[0].strip() == "<!-- factory-spec v1 -->":
            try:
                i = lines.index("---", 1)
                j = lines.index("---", i + 1)
                fm = yaml.safe_load("\n".join(lines[i + 1 : j])) or {}
                wt = str(fm.get("work_type") or "")
            except (ValueError, yaml.YAMLError):
                wt = ""
    flag, err = check_verify_main(text, wt, args.base, timeout_s=args.timeout)
    print(flag)
    if err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())