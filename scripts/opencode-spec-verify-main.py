#!/usr/bin/env python3
"""Run a draft spec's Verification on current main (#382). Used from opencode-spec-draft.py only."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PATH_IN_TICKS = re.compile(r"`([^`]+)`")
FAILED_EXIT = re.compile(r"^\s*FAILED line \d+: exit (\d+):", re.M)
INVALID_OUT = re.compile(
    r"no tests ran|collected 0 items|pytest: error|errors during collection|usage error|"
    r"syntaxerror|syntax error|not run \(|not enough time left",
    re.I,
)


def section(spec: str, heading: str) -> str:
    m = re.search(rf"^##[ \t]+{re.escape(heading)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)", spec, re.M | re.S)
    return m.group(1) if m else ""


def verification_bash(spec: str) -> str:
    ver = section(spec, "Verification")
    m = re.search(r"^```(?:bash|sh)[ \t]*\n(.*)^```[ \t]*$", ver, re.M | re.S)
    return m.group(1) if m else ""


def fix_expected_lines_in_verification(spec: str) -> tuple[str, bool]:
    ver = section(spec, "Verification")
    m = re.search(r"(^```(?:bash|sh)[ \t]*\n)(.*?)(^```[ \t]*$)", ver, re.M | re.S)
    if not m:
        return spec, False
    open_, body, close = m.group(1), m.group(2), m.group(3)
    moved = [ln.strip() for ln in body.splitlines() if re.match(r"^\s*Expected:", ln)]
    if not moved:
        return spec, False
    kept = "\n".join(ln for ln in body.splitlines() if not re.match(r"^\s*Expected:", ln)).rstrip("\n")
    new_ver = ver[: m.start()] + open_ + kept + ("\n" if kept else "") + close + "\n" + "\n".join(moved) + ver[m.end() :]
    start = spec.find("## Verification")
    end = spec.find("\n## ", start + 3)
    head, tail = spec[:start], (spec[end + 1 :] if end != -1 else "")
    return head + new_ver + tail, True


def planned_paths(spec: str) -> set[str]:
    out: set[str] = set()
    for line in section(spec, "Files").splitlines():
        low = line.lower()
        if not any(k in low for k in ("create:", "modify:", "edit:", "change:", "add:")):
            continue
        for p in PATH_IN_TICKS.findall(line):
            p = p.strip()
            if p and not p.endswith("/"):
                out.add(p)
    return out


_PYPATH = re.compile(r"([^\s#;|&`\"']+\.py)\b")
_LINE_M_PYTEST = re.compile(r"python3?[ \t]+-m[ \t]+pytest\b")
_LINE_BARE_PYTEST = re.compile(r"\bpytest\b")


def pytest_targets(block: str) -> list[str]:
    paths: list[str] = []
    for line in block.splitlines():
        if not (_LINE_M_PYTEST.search(line) or _LINE_BARE_PYTEST.search(line)):
            continue
        paths.extend(m.group(1) for m in _PYPATH.finditer(line))
    return paths


def _pytest_target_rows(spec: str, base: Path) -> list[tuple[str, bool, bool]]:
    block = verification_bash(spec)
    if not block.strip():
        return []
    planned = planned_paths(spec)
    seen: set[str] = set()
    rows: list[tuple[str, bool, bool]] = []
    for rel in pytest_targets(block):
        if rel in seen:
            continue
        seen.add(rel)
        rows.append((rel, rel in planned, (base / rel).is_file()))
    return rows


def planned_missing_pytest_ok(spec: str, base: Path, evidence: str) -> bool:
    for rel, in_planned, on_main in _pytest_target_rows(spec, base):
        if in_planned and not on_main and (
            rel in evidence or re.search(r"exit 4\b|file or directory not found|not found:", evidence, re.I)
        ):
            return True
    return False


def run_verify_on_main(spec_text: str, base: Path, timeout_s: int = 180) -> tuple[bool, str]:
    base = base.resolve()
    if not (base / ".git").exists():
        return False, "verify on main: base is not a git checkout"
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as sf:
        sf.write(spec_text)
        spec_path = sf.name
    out = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False).name
    empty_patch = tempfile.NamedTemporaryFile("w", delete=False).name
    try:
        env = {**os.environ}
        env.setdefault("OC_VERIFY_MIN_TIMEOUT", "5")
        r = subprocess.run(
            ["bash", str(HERE / "opencode-verify.sh"), "--spec", spec_path, "--base", str(base),
             "--patch", empty_patch, "--out", out, "--timeout", str(timeout_s)],
            capture_output=True, text=True, env=env, cwd=ROOT,
        )
        evidence = Path(out).read_text(encoding="utf-8", errors="replace") if Path(out).is_file() else ""
        if not evidence.strip():
            evidence = (r.stderr or r.stdout or "").strip()
        return bool(evidence.strip()), evidence
    finally:
        for p in (spec_path, out, empty_patch):
            Path(p).unlink(missing_ok=True)


def _invalid_reason(evidence: str, spec: str, base: Path) -> str:
    if re.search(r"timed out after \d+s", evidence, re.I):
        return "timed out"
    if re.search(r"^\s*FAILED line \d+: exit 127:", evidence, re.M):
        return "exit 127"
    if planned_missing_pytest_ok(spec, base, evidence):
        return ""
    if "no module named pytest" in evidence.lower():
        return "pytest not available in verify venv"
    for rel, in_planned, on_main in _pytest_target_rows(spec, base):
        if not in_planned and not on_main and rel in evidence:
            return f"pytest target {rel} not on main and not in Files as Create/Modify"
    for exit_m in FAILED_EXIT.finditer(evidence):
        code = int(exit_m.group(1))
        if code in (4, 5):
            return f"exit {code}"
    if INVALID_OUT.search(evidence):
        return INVALID_OUT.search(evidence).group(0)  # type: ignore[union-attr]
    if re.search(r"^\s*FAILED line \d+: exit 2:", evidence, re.M):
        return "exit 2"
    return ""


def classify_verify_main(
    evidence: str, work_type: str, spec: str, base: Path,
) -> tuple[str, str]:
    wt = (work_type or "").strip().lower()
    if wt != "code":
        return "skipped", ""
    if not evidence.strip():
        return "skipped", ""
    if "PASS: every command exited 0" in evidence:
        return "false", (
            "Verification passed on current main (exit 0); it must fail before the fix and pass after"
        )
    bad = _invalid_reason(evidence, spec, base)
    if bad:
        excerpt = evidence.strip()[:2400]
        return "false", (
            f"Verification on main failed for a harness reason (not a failing assertion), "
            f"e.g. {bad}. Fix the bash block or tests. Harness output:\n{excerpt}"
        )
    if planned_missing_pytest_ok(spec, base, evidence):
        return "true", ""
    if "FAIL:" in evidence or "FAILED line" in evidence:
        return "true", ""
    return "false", "Could not classify Verification on main; treat as invalid. Output:\n" + evidence.strip()[:2000]


def check_verify_main(
    spec_text: str, work_type: str, base: Path, timeout_s: int = 180,
) -> tuple[str, str, str]:
    """(verification_fails_on_main, repair_problem, skip_warning). Never raises."""
    try:
        wt = (work_type or "").strip().lower()
        if wt != "code":
            return "skipped", "", ""
        ran, evidence = run_verify_on_main(spec_text, base, timeout_s=timeout_s)
        if not ran:
            msg = evidence or "Verification on main did not run"
            return "skipped", "", msg
        flag, prob = classify_verify_main(evidence, work_type, spec_text, base)
        return flag, prob, ""
    except Exception as exc:  # noqa: BLE001 — harness must not crash draft build
        return "skipped", "", f"Verification on main not run: {exc}"