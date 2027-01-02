#!/usr/bin/env python3
"""Route the run model and check the issue spend cap before any DeepInfra spend (#91, #92, #412).

Thin, deterministic, offline decision layer. Model routing is in scripts/factory-route-model.py
(subprocess). No cost prediction at run start; refuse when prior recorded spend is at or over
budget.issue_cap_usd.

Refusal exits 3 and writes `refused=<code>` to $GITHUB_OUTPUT for the notify job.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from factory_spec_front_matter import split_front_matter as _split_spec_front_matter  # noqa: E402

SPEC_MARKER = "<!-- factory-spec v1 -->"
MODEL_ID_RE = re.compile(r"^[A-Za-z0-9._/-]+$")

REFUSAL_CODES = frozenset({
    "no_approved_spec", "spec_not_approved", "spec_issue_mismatch", "spec_check_failed",
    "router_failed", "model_not_allowed", "cap_unset", "over_cap", "empty_instruction",
})


def resolve_runs_dir() -> Path:
    cwd = Path("factory/runs")
    if cwd.is_dir():
        return cwd
    return ROOT / "factory" / "runs"


DEFAULT_RUNS_DIR = resolve_runs_dir()


def resolve_models_yaml() -> Path:
    """Adopter override wins when it defines default_model or legacy routing_rules."""
    cwd = Path(".factory/models.yaml")
    if cwd.is_file():
        try:
            text = cwd.read_text(encoding="utf-8")
            if "default_model:" in text or "routing_rules:" in text:
                return cwd
        except OSError:
            pass
    env_tpl = os.environ.get("FACTORY_TEMPLATE_DIR", "").strip()
    if env_tpl:
        candidate = Path(env_tpl) / ".factory" / "models.yaml"
        if candidate.is_file():
            return candidate
    return ROOT / ".factory" / "models.yaml"


DEFAULT_MODELS = resolve_models_yaml()


def instruction_after_oc_build(body: str) -> str:
    if not isinstance(body, str):
        return ""
    s = body.lstrip()
    if not s.startswith("/oc"):
        return s
    s = s[3:]
    return s.lstrip()


def split_marker(text: str) -> tuple[str, str]:
    idx = text.find(SPEC_MARKER)
    if idx == -1:
        return "", text
    end = text.find("\n", idx)
    end = len(text) if end == -1 else end + 1
    return text[:end], text[end:]


def split_front_matter(text: str) -> tuple[dict[str, Any] | None, str]:
    fm, body, _ = _split_spec_front_matter(text)
    if fm is not None and "__yaml_error__" in fm:
        return None, body
    return fm, body


_REFUSAL_OUT: list[Path] = []


def refuse(reason: str, code: str, extra: dict[str, str] | None = None) -> int:
    assert code in REFUSAL_CODES
    print(f"run-start: refused: {reason}", file=sys.stderr)
    for out in _REFUSAL_OUT:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"refused={code}\n")
            for k, v in (extra or {}).items():
                fh.write(f"{k}={v}\n")
    return 3


def _spec_check_mod():
    name = "factory_spec_check_rs"
    spec = importlib.util.spec_from_file_location(name, HERE / "factory-spec-check.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def call_spec_check(spec: Path, repo_root: Path) -> bool:
    script = ROOT / "scripts" / "factory-spec-check.py"
    res = subprocess.run(
        [sys.executable, str(script), str(spec), "--repo-root", str(repo_root)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def route_model(spec: Path, models: Path, labels: Path | None) -> dict[str, Any] | None:
    script = ROOT / "scripts" / "factory-route-model.py"
    cmd = [sys.executable, str(script), "--models", str(models), "--json", str(spec)]
    if labels is not None and labels.is_file():
        cmd.extend(["--labels", str(labels)])
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError:
        return None


def _issue_spend_mod():
    spec = importlib.util.spec_from_file_location("factory_issue_spend", HERE / "factory-issue-spend.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def is_deepinfra_model(model_id: str, models_data: dict[str, Any]) -> bool:
    if not MODEL_ID_RE.match(model_id):
        return False
    for row in models_data.get("models", []):
        if row.get("id") == model_id and row.get("provider") == "deepinfra":
            return True
    return False


def run_id_from_env() -> str:
    run_id = os.environ.get("GITHUB_RUN_ID")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    if run_id and attempt:
        return f"gha-{run_id}-{attempt}"
    return "gha-local-1"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", type=Path, required=True)
    parser.add_argument("--issue", type=str, required=True)
    parser.add_argument("--comments-json", type=Path, action="append", default=None)
    parser.add_argument("--kind", choices=("build", "fix"), default="build")
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--models", type=Path, default=DEFAULT_MODELS)
    parser.add_argument("--labels", type=Path, default=None, help="issue-labels.txt")
    parser.add_argument("--github-output", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--repo-root", type=Path, default=None)
    args = parser.parse_args()
    repo_root = _spec_check_mod().resolve_product_repo_root(args.repo_root)

    if not args.issue.isdigit():
        print(f"issue must be a positive integer, got {args.issue!r}", file=sys.stderr)
        return 2
    issue = int(args.issue)

    comments: list[Any] = []
    for cfile in args.comments_json or []:
        if not cfile.is_file():
            continue
        try:
            parsed = json.loads(cfile.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            print(f"invalid comments JSON: {exc}", file=sys.stderr)
            return 2
        if not isinstance(parsed, list):
            print("comments JSON must be an array", file=sys.stderr)
            return 2
        comments.extend(parsed)

    github_output = args.github_output
    if github_output is None:
        env_out = os.environ.get("GITHUB_OUTPUT")
        if env_out:
            github_output = Path(env_out)
    if github_output is not None:
        _REFUSAL_OUT.append(github_output)

    if args.kind == "build" and "OC_INSTRUCTION" in os.environ:
        raw = os.environ["OC_INSTRUCTION"]
        if not instruction_after_oc_build(raw):
            return refuse(
                "empty instruction after /oc prefix; add text after /oc",
                "empty_instruction",
            )

    if not args.spec.is_file():
        return refuse("no approved spec for this issue", "no_approved_spec")
    try:
        spec_text = args.spec.read_text(encoding="utf-8")
    except OSError:
        return refuse("cannot read the spec", "no_approved_spec")

    _, rest = split_marker(spec_text)
    fm, _ = split_front_matter(rest)
    if fm is None:
        return refuse("spec has no YAML front matter", "spec_not_approved")
    if fm.get("status") != "approved":
        return refuse(f"spec status is {fm.get('status')!r}, not approved", "spec_not_approved")
    if fm.get("issue") != issue:
        return refuse(
            f"spec issue {fm.get('issue')!r} does not match --issue {issue}", "spec_issue_mismatch"
        )
    if not call_spec_check(args.spec, repo_root):
        return refuse("spec fails factory-spec-check", "spec_check_failed")

    if not args.models.is_file():
        print(f"models file not found: {args.models}", file=sys.stderr)
        return 2
    try:
        models_data = yaml.safe_load(args.models.read_text(encoding="utf-8"))
    except (yaml.YAMLError, OSError):
        print(f"cannot read models file: {args.models}", file=sys.stderr)
        return 2
    if not isinstance(models_data, dict):
        print(f"models file must be a YAML mapping: {args.models}", file=sys.stderr)
        return 2

    labels_path = args.labels
    if labels_path is None:
        beside = args.spec.parent / "issue-labels.txt"
        if beside.is_file():
            labels_path = beside

    routed = route_model(args.spec, args.models, labels_path)
    if routed is None:
        return refuse("model router failed or produced no result", "router_failed")
    model_id = routed.get("model")
    routed_rule = routed.get("routed_rule")
    if model_id is None or routed_rule is None:
        return refuse("router output is missing model or routed_rule", "router_failed")
    if not is_deepinfra_model(str(model_id), models_data):
        return refuse(
            f"model {model_id!r} is not a deepinfra model in models.yaml", "model_not_allowed"
        )

    spend_mod = _issue_spend_mod()
    prior, warned = spend_mod.issue_prior_spend(issue, args.runs_dir, comments)

    budget = models_data.get("budget") or {}
    cap_raw = budget.get("issue_cap_usd")
    if cap_raw is None:
        return refuse("models.yaml budget.issue_cap_usd is not set", "cap_unset")
    cap = float(cap_raw)

    if prior >= cap:
        return refuse(
            f"prior spend ${prior:.4f} is at or over the ${cap:.2f} issue cap",
            "over_cap",
            {
                "prior_spend_usd": f"{prior:.4f}",
                "cap_usd": f"{cap:.2f}",
            },
        )

    for w in warned:
        print(f"warning: {w}", file=sys.stderr)

    run_id = run_id_from_env()
    route_reason = str(routed.get("route") or "default")
    lines = [
        f"model=deepinfra/{model_id}",
        f"model_id={model_id}",
        f"routed_rule={routed_rule}",
        f"route_reason={route_reason}",
        f"retry_of=none",
        f"prior_spend_usd={prior:.4f}",
        f"cap_usd={cap:.2f}",
        f"run_id={run_id}",
    ]
    for line in lines:
        print(line)

    if github_output is not None:
        with open(github_output, "a", encoding="utf-8") as fh:
            for line in lines:
                fh.write(line + "\n")

    if args.out is not None:
        out_obj = {
            "model": f"deepinfra/{model_id}",
            "model_id": model_id,
            "routed_rule": routed_rule,
            "route_reason": route_reason,
            "retry_of": "none",
            "prior_spend_usd": prior,
            "cap_usd": cap,
            "run_id": run_id,
        }
        args.out.write_text(
            json.dumps(out_obj, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    return 0


if __name__ == "__main__":
    sys.exit(main())