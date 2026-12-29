#!/usr/bin/env python3
"""Offline contract check for docs/reusable-workflows reusable templates and callers.

Validates YAML shape, workflow_call contracts, action SHA pins, permissions, and
caller/reusable input-secret alignment (Refs #156, #178, #182).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None  # type: ignore

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT / "docs" / "reusable-workflows"

SHA_RE = re.compile(r"^[0-9a-f]{40}$", re.IGNORECASE)
USES_RE = re.compile(r"^\s*(?:-\s*)?uses:\s*['\"]?([^'\"#\s]+)", re.IGNORECASE)
REPOSITORY_LINE_RE = re.compile(
    r"^\s*repository:\s*([A-Za-z0-9][A-Za-z0-9_.${}/-]+)\s*(?:#.*)?$"
)
PERSONAL_ORG_SLUG_RE = re.compile(r"Data-Science-Link", re.IGNORECASE)
PERSONAL_ORG_IN_COMMENT_RE = re.compile(
    r"Data-Science-Link/software_factory_template"
)
SECRET_PATTERNS = (
    re.compile(r"sk-[a-z0-9]{10,}", re.IGNORECASE),
    re.compile(r"ghp_[a-zA-Z0-9]{20,}"),
    re.compile(r"""api[_-]?key\s*[:=]\s*['\"][^'\"]+['\"]""", re.IGNORECASE),
)
ALLOWED_REPO_TOKENS = frozenset(
    {
        "{{TEMPLATE_REPO}}",
        "YOUR_ORG/software_factory_template",
        "${{ github.repository }}",
    }
)
BROAD_PERMISSIONS = frozenset(
    {"write-all", "all", "administration", "actions", "attestations"}
)
PERMISSION_RANK = {"read": 1, "write": 2}
CALLER_PIN_RE = re.compile(
    r"reusable-[-\w]+\.ya?ml@(v\d+\.\d+\.\d+|[0-9a-f]{40}|\{\{TAG\}\})",
    re.IGNORECASE,
)
LOCAL_REUSABLE_USES_RE = re.compile(
    r"(?:^|/)(reusable-[-\w]+\.ya?ml)@", re.IGNORECASE
)
FACTORY_SITE_DEPLOY_MODES = frozenset({"auto", "standalone", "artifact-only"})
FACTORY_SITE_BUNDLE_ARTIFACT = "factory-site-bundle"


@dataclass
class Finding:
    check: str
    status: str  # pass | warn | fail
    file: str
    detail: str
    job: str | None = None
    line: int | None = None
    refs: list[str] = field(default_factory=lambda: ["#156", "#178", "#182"])


def normalize_workflow_data(data: dict[str, Any]) -> dict[str, Any]:
    """PyYAML 1.1 treats bare `on:` as boolean True; restore workflow trigger key."""
    if True in data and "on" not in data:
        data = dict(data)
        data["on"] = data.pop(True)
    return data


def load_yaml(path: Path) -> tuple[dict[str, Any], str]:
    text = path.read_text(encoding="utf-8")
    if yaml is None:
        raise RuntimeError("PyYAML is required; install requirements-factory.txt")
    data = yaml.safe_load(text) or {}
    if not isinstance(data, dict):
        data = {}
    data = normalize_workflow_data(data)
    return data, text


def summarize(findings: list[Finding]) -> dict[str, int]:
    out = {"pass": 0, "warn": 0, "fail": 0}
    for f in findings:
        out[f.status] = out.get(f.status, 0) + 1
    out["total"] = len(findings)
    return out


def action_ref_pinned(ref: str) -> bool:
    if "@" not in ref:
        return False
    if ref.strip().startswith("./") or "/.github/workflows/reusable-" in ref:
        return True
    _action, pin = ref.rsplit("@", 1)
    if "/" in pin:
        return False
    return bool(SHA_RE.match(pin))


def permissions_value_broad(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.lower() in BROAD_PERMISSIONS
    if isinstance(value, dict):
        for k, v in value.items():
            if str(k).lower() in BROAD_PERMISSIONS:
                return True
            if permissions_value_broad(v):
                return True
    return False


def strip_comment_lines(text: str) -> str:
    lines = text.splitlines()
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    return "\n".join(lines)


def workflow_call_block(data: dict[str, Any]) -> dict[str, Any]:
    on = data.get("on")
    if not isinstance(on, dict):
        return {}
    wc = on.get("workflow_call")
    return wc if isinstance(wc, dict) else {}


def has_workflow_call(data: dict[str, Any]) -> bool:
    on = data.get("on")
    return isinstance(on, dict) and "workflow_call" in on


def input_required_without_default(defn: dict[str, Any]) -> bool:
    if not defn.get("required"):
        return False
    return "default" not in defn


def normalize_permissions_map(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    out: dict[str, str] = {}
    for key, val in value.items():
        if val is None:
            continue
        out[str(key).lower()] = str(val).lower()
    return out


def effective_job_permissions(
    workflow_data: dict[str, Any], job: dict[str, Any]
) -> dict[str, str]:
    top = normalize_permissions_map(workflow_data.get("permissions"))
    job_p = job.get("permissions")
    if job_p is None:
        return dict(top)
    return normalize_permissions_map(job_p) if isinstance(job_p, dict) else dict(top)


def union_reusable_job_permissions(reusable_data: dict[str, Any]) -> dict[str, str]:
    jobs = reusable_data.get("jobs") or {}
    if not isinstance(jobs, dict):
        return {}
    merged: dict[str, str] = {}
    for job in jobs.values():
        if not isinstance(job, dict) or "runs-on" not in job:
            continue
        eff = effective_job_permissions(reusable_data, job)
        for key, level in eff.items():
            prev = merged.get(key)
            if prev is None or PERMISSION_RANK.get(level, 0) > PERMISSION_RANK.get(
                prev, 0
            ):
                merged[key] = level
    return dict(sorted(merged.items()))


def caller_job_permissions_match(
    caller_job: dict[str, Any], required: dict[str, str]
) -> tuple[bool, str]:
    got = normalize_permissions_map(caller_job.get("permissions"))
    missing: list[str] = []
    weak: list[str] = []
    extra: list[str] = []
    for key, need in required.items():
        if key not in got:
            missing.append(f"{key}: {need}")
            continue
        if PERMISSION_RANK.get(got[key], 0) < PERMISSION_RANK.get(need, 0):
            weak.append(f"{key}: need {need}, got {got[key]}")
    for key in got:
        if key not in required:
            extra.append(f"{key}: {got[key]}")
    if missing or weak or extra:
        parts: list[str] = []
        if missing:
            parts.append(f"missing {', '.join(missing)}")
        if weak:
            parts.append(f"insufficient {', '.join(weak)}")
        if extra:
            parts.append(f"extra {', '.join(extra)}")
        want = ", ".join(f"{k}: {v}" for k, v in required.items()) or "(none)"
        have = ", ".join(f"{k}: {v}" for k, v in got.items()) or "(none)"
        return False, f"{'; '.join(parts)} (need {{{want}}}, got {{{have}}})"
    return True, "caller job permissions match reusable union"


def has_top_level_concurrency(data: dict[str, Any]) -> bool:
    return "concurrency" in data and data.get("concurrency") is not None


def check_factory_site_reusable(
    path: Path, data: dict[str, Any], text: str, rel: str
) -> list[Finding]:
    """Contract checks specific to reusable-factory-site (v0.1.6+)."""
    if path.name != "reusable-factory-site.yml":
        return []
    findings: list[Finding] = []
    wc = workflow_call_block(data)
    inputs_def = wc.get("inputs") if isinstance(wc.get("inputs"), dict) else {}
    mode_def = inputs_def.get("deploy_mode")
    if not isinstance(mode_def, dict):
        findings.append(
            Finding(
                check="factory_site_deploy_mode",
                status="fail",
                file=rel,
                detail="missing workflow_call.inputs.deploy_mode",
            )
        )
    else:
        default = mode_def.get("default")
        if default not in FACTORY_SITE_DEPLOY_MODES:
            findings.append(
                Finding(
                    check="factory_site_deploy_mode",
                    status="fail",
                    file=rel,
                    detail=f"deploy_mode default must be one of {sorted(FACTORY_SITE_DEPLOY_MODES)}",
                )
            )
        else:
            findings.append(
                Finding(
                    check="factory_site_deploy_mode",
                    status="pass",
                    file=rel,
                    detail="defines deploy_mode with auto default",
                )
            )
    if "deploy_pages" not in inputs_def:
        findings.append(
            Finding(
                check="factory_site_deploy_pages_compat",
                status="warn",
                file=rel,
                detail="missing deploy_pages input (v0.1.5 backward compatibility)",
            )
        )
    else:
        findings.append(
            Finding(
                check="factory_site_deploy_pages_compat",
                status="pass",
                file=rel,
                detail="keeps deploy_pages for v0.1.5 callers",
            )
        )
    if FACTORY_SITE_BUNDLE_ARTIFACT not in text:
        findings.append(
            Finding(
                check="factory_site_bundle_artifact",
                status="fail",
                file=rel,
                detail=f"workflow must upload artifact name {FACTORY_SITE_BUNDLE_ARTIFACT!r}",
            )
        )
    else:
        findings.append(
            Finding(
                check="factory_site_bundle_artifact",
                status="pass",
                file=rel,
                detail=f"uploads {FACTORY_SITE_BUNDLE_ARTIFACT!r} for artifact-only mode",
            )
        )
    if "factory-site-deploy-mode.sh" not in text:
        findings.append(
            Finding(
                check="factory_site_mode_script",
                status="fail",
                file=rel,
                detail="must call scripts/factory-site-deploy-mode.sh to resolve deploy mode",
            )
        )
    else:
        findings.append(
            Finding(
                check="factory_site_mode_script",
                status="pass",
                file=rel,
                detail="calls factory-site-deploy-mode.sh",
            )
        )
    return findings


def find_jobs_with_reusable_uses(data: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    jobs = data.get("jobs") or {}
    if not isinstance(jobs, dict):
        return []
    out: list[tuple[str, dict[str, Any]]] = []
    for job_id, job in jobs.items():
        if isinstance(job, dict) and "uses" in job:
            out.append((str(job_id), job))
    return out


def check_reusable_file(path: Path, base: Path) -> list[Finding]:
    rel = path.relative_to(base).as_posix()
    findings: list[Finding] = []
    try:
        data, text = load_yaml(path)
    except Exception as exc:  # noqa: BLE001
        return [
            Finding(
                check="yaml_parse",
                status="fail",
                file=rel,
                detail=f"YAML parse error: {exc}",
            )
        ]

    if not has_workflow_call(data):
        findings.append(
            Finding(
                check="workflow_call",
                status="fail",
                file=rel,
                detail="missing on.workflow_call",
            )
        )
    else:
        findings.append(
            Finding(
                check="workflow_call",
                status="pass",
                file=rel,
                detail="defines on.workflow_call",
            )
        )

    if "permissions" not in data:
        findings.append(
            Finding(
                check="reusable_permissions",
                status="fail",
                file=rel,
                detail="reusable workflow missing top-level permissions:",
            )
        )
    elif permissions_value_broad(data.get("permissions")):
        findings.append(
            Finding(
                check="reusable_permissions",
                status="fail",
                file=rel,
                detail=f"overly broad permissions: {data.get('permissions')!r}",
            )
        )
    else:
        findings.append(
            Finding(
                check="reusable_permissions",
                status="pass",
                file=rel,
                detail="explicit scoped top-level permissions",
            )
        )

    body = strip_comment_lines(text)
    for pat in SECRET_PATTERNS:
        if pat.search(body):
            findings.append(
                Finding(
                    check="hardcoded_secret",
                    status="fail",
                    file=rel,
                    detail="possible hardcoded secret pattern in reusable workflow",
                )
            )
            break
    else:
        findings.append(
            Finding(
                check="hardcoded_secret",
                status="pass",
                file=rel,
                detail="no hardcoded secret patterns",
            )
        )

    personal_hits = 0
    for i, line in enumerate(text.splitlines(), start=1):
        m = REPOSITORY_LINE_RE.match(line)
        if m:
            slug = m.group(1).strip("'\"")
            if slug in ALLOWED_REPO_TOKENS or "{{" in slug or slug.startswith("YOUR_"):
                continue
            if "/" in slug and not slug.startswith("actions/"):
                findings.append(
                    Finding(
                        check="personal_repo",
                        status="fail",
                        file=rel,
                        line=i,
                        detail=(
                            f"hardcoded repository {slug!r}; use {{{{TEMPLATE_REPO}}}} "
                            "for template checkouts"
                        ),
                    )
                )
                personal_hits += 1
        if line.startswith("#") and PERSONAL_ORG_IN_COMMENT_RE.search(line):
            findings.append(
                Finding(
                    check="personal_repo",
                    status="fail",
                    file=rel,
                    line=i,
                    detail="comment references a personal template org; use a placeholder",
                )
            )
            personal_hits += 1
    if personal_hits == 0:
        findings.append(
            Finding(
                check="personal_repo",
                status="pass",
                file=rel,
                detail="no hardcoded personal repository names",
            )
        )

    unpinned: list[str] = []
    for i, line in enumerate(text.splitlines(), start=1):
        um = USES_RE.match(line)
        if not um:
            continue
        ref = um.group(1)
        if "/.github/workflows/reusable-" in ref:
            continue
        if not action_ref_pinned(ref):
            unpinned.append(f"line {i}: {ref}")
    if unpinned:
        for detail in unpinned:
            findings.append(
                Finding(
                    check="action_pin",
                    status="fail",
                    file=rel,
                    detail=f"uses {detail} is not pinned to a 40-character commit SHA",
                )
            )
    else:
        findings.append(
            Finding(
                check="action_pin",
                status="pass",
                file=rel,
                detail="every third-party uses: is pinned to a commit SHA",
            )
        )

    findings.extend(check_factory_site_reusable(path, data, text, rel))
    findings.extend(check_opencode_verify_cache(path, data, text, rel))
    return findings


OC_VERIFY_CACHE_FILES = frozenset(
    {"reusable-opencode-run.yml", "reusable-opencode-fix.yml"}
)
RUNNER_TEMP_ENV_RE = re.compile(r"\$\{\{\s*runner\.")


def _job_env_has_runner_context(job: dict[str, Any]) -> bool:
    env = job.get("env")
    if not isinstance(env, dict):
        return False
    for val in env.values():
        if isinstance(val, str) and RUNNER_TEMP_ENV_RE.search(val):
            return True
    return False


def check_opencode_verify_cache(
    path: Path, data: dict[str, Any], text: str, rel: str
) -> list[Finding]:
    """#372: /oc run and fix jobs persist adopter deps under /tmp, never runner.temp."""
    if path.name not in OC_VERIFY_CACHE_FILES:
        return []
    findings: list[Finding] = []
    jobs = data.get("jobs") or {}
    agent = jobs.get("agent") if isinstance(jobs, dict) else None
    if not isinstance(agent, dict):
        return [
            Finding(
                check="oc_verify_cache",
                status="fail",
                file=rel,
                detail="missing agent job for harness verification cache",
                refs=["#372"],
            )
        ]

    if _job_env_has_runner_context(agent) or (
        isinstance(data.get("env"), dict)
        and any(
            isinstance(v, str) and RUNNER_TEMP_ENV_RE.search(v)
            for v in data.get("env", {}).values()
        )
    ):
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="fail",
                file=rel,
                job="agent",
                detail="job-level or workflow-level env must not use ${{ runner.* }}",
                refs=["#372"],
            )
        )
    else:
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="pass",
                file=rel,
                job="agent",
                detail="no ${{ runner.* }} in workflow-level or agent job-level env",
                refs=["#372"],
            )
        )

    env = agent.get("env") if isinstance(agent.get("env"), dict) else {}
    uv_dir = str(env.get("UV_CACHE_DIR") or "")
    pip_dir = str(env.get("PIP_CACHE_DIR") or "")
    if uv_dir.startswith("/tmp/") and pip_dir.startswith("/tmp/"):
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="pass",
                file=rel,
                job="agent",
                detail="UV_CACHE_DIR and PIP_CACHE_DIR are under /tmp",
                refs=["#372"],
            )
        )
    else:
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="fail",
                file=rel,
                job="agent",
                detail="agent job env must set UV_CACHE_DIR and PIP_CACHE_DIR under /tmp",
                refs=["#372"],
            )
        )

    if agent.get("cache-mode") == "write":
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="pass",
                file=rel,
                job="agent",
                detail="agent job cache-mode is write so issue_comment runs can save the cache",
                refs=["#372"],
            )
        )
    else:
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="fail",
                file=rel,
                job="agent",
                detail="agent job must set cache-mode: write (issue_comment default is read-only)",
                refs=["#372"],
            )
        )

    has_uv = "astral-sh/setup-uv@" in text and "enable-cache: true" in text
    has_pip_cache = "actions/cache@" in text and "/tmp/oc-verify-pip-cache" in text
    hash_ok = "hashFiles(" in text and "pyproject.toml" in text
    tmp_ok = "/tmp/oc-verify-uv-cache" in text
    if has_uv and has_pip_cache and hash_ok and tmp_ok:
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="pass",
                file=rel,
                job="agent",
                detail="setup-uv cache and pip fallback cache keyed on adopter dependency files",
                refs=["#372"],
            )
        )
    else:
        findings.append(
            Finding(
                check="oc_verify_cache",
                status="fail",
                file=rel,
                job="agent",
                detail=(
                    "agent job must install setup-uv with enable-cache, restore "
                    "actions/cache at /tmp/oc-verify-pip-cache, and hash adopter "
                    "requirements/pyproject/lockfiles"
                ),
                refs=["#372"],
            )
        )
    return findings


def paired_reusable_name(caller_path: Path) -> str:
    return f"reusable-{caller_path.stem}.yml"


def check_caller_file(
    caller_path: Path,
    reusable_path: Path | None,
    base: Path,
) -> list[Finding]:
    rel = caller_path.relative_to(base).as_posix()
    findings: list[Finding] = []
    expected_reusable = paired_reusable_name(caller_path)

    if reusable_path is None or not reusable_path.is_file():
        findings.append(
            Finding(
                check="caller_pair",
                status="fail",
                file=rel,
                detail=f"missing paired reusable file {expected_reusable}",
            )
        )
        return findings

    try:
        caller_data, caller_text = load_yaml(caller_path)
        reusable_data, _ = load_yaml(reusable_path)
    except Exception as exc:  # noqa: BLE001
        return [
            Finding(
                check="yaml_parse",
                status="fail",
                file=rel,
                detail=f"YAML parse error: {exc}",
            )
        ]

    org_leaks = 0
    for i, line in enumerate(caller_text.splitlines(), start=1):
        if not PERSONAL_ORG_SLUG_RE.search(line):
            continue
        org_leaks += 1
        findings.append(
            Finding(
                check="caller_org_leak",
                status="fail",
                file=rel,
                line=i,
                detail=(
                    "hardcoded personal org slug; use YOUR_ORG/software_factory_template "
                    "or {{TEMPLATE_REPO}} placeholders only"
                ),
            )
        )
    if org_leaks == 0:
        findings.append(
            Finding(
                check="caller_org_leak",
                status="pass",
                file=rel,
                detail="no hardcoded personal org repository slugs",
            )
        )

    if "permissions" not in caller_data:
        findings.append(
            Finding(
                check="caller_permissions",
                status="fail",
                file=rel,
                detail="caller workflow missing top-level permissions:",
            )
        )
    elif permissions_value_broad(caller_data.get("permissions")):
        findings.append(
            Finding(
                check="caller_permissions",
                status="fail",
                file=rel,
                detail=f"caller permissions too broad: {caller_data.get('permissions')!r}",
            )
        )
    elif caller_data.get("permissions") != {}:
        findings.append(
            Finding(
                check="caller_permissions",
                status="fail",
                file=rel,
                detail=(
                    "caller top-level permissions must be {} (lock default); "
                    "grant scopes on the job that calls the reusable workflow"
                ),
            )
        )
    else:
        findings.append(
            Finding(
                check="caller_permissions",
                status="pass",
                file=rel,
                detail="caller top-level permissions: {}",
            )
        )

    if has_top_level_concurrency(reusable_data):
        if has_top_level_concurrency(caller_data):
            findings.append(
                Finding(
                    check="caller_concurrency",
                    status="fail",
                    file=rel,
                    detail=(
                        "caller must not declare top-level concurrency: when the paired "
                        "reusable workflow defines concurrency, duplicate groups deadlock "
                        "on workflow_call (remove concurrency: from the caller)"
                    ),
                )
            )
        else:
            findings.append(
                Finding(
                    check="caller_concurrency",
                    status="pass",
                    file=rel,
                    detail=(
                        "caller has no top-level concurrency; reusable workflow owns "
                        "the concurrency group"
                    ),
                )
            )
    else:
        findings.append(
            Finding(
                check="caller_concurrency",
                status="pass",
                file=rel,
                detail="reusable workflow has no top-level concurrency",
            )
        )

    reusable_jobs = find_jobs_with_reusable_uses(caller_data)
    if not reusable_jobs:
        findings.append(
            Finding(
                check="caller_uses",
                status="fail",
                file=rel,
                detail="caller has no job with uses: (reusable workflow call)",
            )
        )
        return findings

    wc = workflow_call_block(reusable_data)
    inputs_def = wc.get("inputs") if isinstance(wc.get("inputs"), dict) else {}
    secrets_def = wc.get("secrets") if isinstance(wc.get("secrets"), dict) else {}
    required_job_perms = union_reusable_job_permissions(reusable_data)

    for job_id, job in reusable_jobs:
        ok_perm, perm_detail = caller_job_permissions_match(job, required_job_perms)
        findings.append(
            Finding(
                check="caller_job_permissions",
                status="pass" if ok_perm else "fail",
                file=rel,
                job=job_id,
                detail=perm_detail,
            )
        )
        uses = str(job.get("uses", ""))
        m = LOCAL_REUSABLE_USES_RE.search(uses)
        if not m:
            findings.append(
                Finding(
                    check="caller_uses",
                    status="fail",
                    file=rel,
                    job=job_id,
                    detail=f"uses does not reference a reusable-*.yml workflow: {uses!r}",
                )
            )
            continue
        got_name = m.group(1)
        if got_name != expected_reusable:
            findings.append(
                Finding(
                    check="caller_uses",
                    status="fail",
                    file=rel,
                    job=job_id,
                    detail=f"uses references {got_name}, expected {expected_reusable}",
                )
            )
        elif not CALLER_PIN_RE.search(uses):
            findings.append(
                Finding(
                    check="caller_uses",
                    status="fail",
                    file=rel,
                    job=job_id,
                    detail=f"uses line lacks semver tag, SHA, or {{{{TAG}}}} pin: {uses!r}",
                )
            )
        else:
            findings.append(
                Finding(
                    check="caller_uses",
                    status="pass",
                    file=rel,
                    job=job_id,
                    detail=f"uses points at {expected_reusable} with a version pin",
                )
            )

        with_block = job.get("with") if isinstance(job.get("with"), dict) else {}
        input_fails = 0
        for key in with_block:
            if key not in inputs_def:
                findings.append(
                    Finding(
                        check="caller_input",
                        status="fail",
                        file=rel,
                        job=job_id,
                        detail=f"unknown input {key!r} (not in reusable workflow_call.inputs)",
                    )
                )
                input_fails += 1
        for in_name, in_def in inputs_def.items():
            if not isinstance(in_def, dict):
                continue
            if input_required_without_default(in_def) and in_name not in with_block:
                findings.append(
                    Finding(
                        check="caller_input",
                        status="fail",
                        file=rel,
                        job=job_id,
                        detail=f"missing required input {in_name!r}",
                    )
                )
                input_fails += 1
        if input_fails == 0:
            findings.append(
                Finding(
                    check="caller_input",
                    status="pass",
                    file=rel,
                    job=job_id,
                    detail="caller with: inputs match reusable contract",
                )
            )

        secrets_block = job.get("secrets")
        if secrets_block == "inherit":
            findings.append(
                Finding(
                    check="caller_secret",
                    status="pass",
                    file=rel,
                    job=job_id,
                    detail="secrets: inherit satisfies reusable workflow_call.secrets",
                )
            )
            continue
        if not secrets_def:
            findings.append(
                Finding(
                    check="caller_secret",
                    status="pass",
                    file=rel,
                    job=job_id,
                    detail="reusable workflow defines no workflow_call.secrets",
                )
            )
            continue
        if not isinstance(secrets_block, dict):
            findings.append(
                Finding(
                    check="caller_secret",
                    status="fail",
                    file=rel,
                    job=job_id,
                    detail="reusable requires secrets but caller has no secrets: mapping",
                )
            )
            continue
        secret_fails = 0
        for key in secrets_block:
            if key not in secrets_def:
                findings.append(
                    Finding(
                        check="caller_secret",
                        status="fail",
                        file=rel,
                        job=job_id,
                        detail=f"unknown secret {key!r} (not in reusable workflow_call.secrets)",
                    )
                )
                secret_fails += 1
        for sec_name, sec_def in secrets_def.items():
            if not isinstance(sec_def, dict):
                continue
            if sec_def.get("required") and sec_name not in secrets_block:
                findings.append(
                    Finding(
                        check="caller_secret",
                        status="fail",
                        file=rel,
                        job=job_id,
                        detail=f"missing required secret {sec_name!r}",
                    )
                )
                secret_fails += 1
        if secret_fails == 0:
            findings.append(
                Finding(
                    check="caller_secret",
                    status="pass",
                    file=rel,
                    job=job_id,
                    detail="caller secrets match reusable contract",
                )
            )

    return findings


def audit_dir(workflows_dir: Path) -> list[Finding]:
    findings: list[Finding] = []
    if not workflows_dir.is_dir():
        return [
            Finding(
                check="layout",
                status="fail",
                file=str(workflows_dir),
                detail="reusable workflows directory not found",
            )
        ]

    reusable_files = sorted(workflows_dir.glob("reusable-*.yml"))
    callers_dir = workflows_dir / "callers"
    caller_files = (
        sorted(callers_dir.glob("*.yml")) + sorted(callers_dir.glob("*.yaml"))
        if callers_dir.is_dir()
        else []
    )

    if not reusable_files:
        findings.append(
            Finding(
                check="layout",
                status="fail",
                file=str(workflows_dir),
                detail="no reusable-*.yml templates found",
            )
        )

    for path in reusable_files:
        findings.extend(check_reusable_file(path, workflows_dir))

    for caller_path in caller_files:
        reusable_path = workflows_dir / paired_reusable_name(caller_path)
        findings.extend(check_caller_file(caller_path, reusable_path, workflows_dir))

    return findings


def render_table(workflows_dir: Path, findings: list[Finding]) -> str:
    summary = summarize(findings)
    lines = [
        "Reusable workflow contract check",
        f"Directory: {workflows_dir}",
        "",
        f"Summary: {summary['pass']} pass, {summary['warn']} warn, {summary['fail']} fail "
        f"({summary['total']} checks)",
        "",
        "| Status | Check | File | Job | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    for f in findings:
        job = f.job or ""
        lines.append(
            f"| {f.status.upper()} | `{f.check}` | `{f.file}` | {job} | {f.detail} |"
        )
    lines.extend(
        [
            "",
            "Re-run: `python3 scripts/factory-reusable-check.py --strict`",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--dir",
        type=Path,
        default=DEFAULT_DIR,
        help="Path to docs/reusable-workflows (default: repo docs tree)",
    )
    ap.add_argument("--json", action="store_true", help="Emit JSON on stdout")
    ap.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 on fail (and on warn when any warn is present)",
    )
    args = ap.parse_args()

    if yaml is None:
        print(
            "factory-reusable-check: PyYAML missing; install: pip install -r requirements-factory.txt",
            file=sys.stderr,
        )
        return 2

    workflows_dir = args.dir.resolve()
    findings = audit_dir(workflows_dir)
    summary = summarize(findings)
    ok = summary["fail"] == 0 and (summary["warn"] == 0 if args.strict else True)
    payload = {
        "ok": ok,
        "dir": str(workflows_dir),
        "summary": summary,
        "findings": [asdict(f) for f in findings],
    }

    if args.json:
        json.dump(payload, sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(render_table(workflows_dir, findings))

    if summary["fail"] > 0:
        return 1
    if args.strict and summary["warn"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())