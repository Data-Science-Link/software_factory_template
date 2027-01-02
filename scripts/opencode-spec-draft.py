#!/usr/bin/env python3
"""/oc spec helper (#78): model choice, the spec run's cost guard, draft extraction and checks.

Script only: the worker writes the spec text; every fact around it (status, model, predicted
build cost, spec-run cost, reviewer, checks) is filled here, never by the model.

  model [--context F] [--labels L] [--guidance G]
                                 print the model for spec runs: the models.yaml routing rule whose
                                 `when` is exactly {work_type: spec, risk: high} (rule 2, V4 Pro)
                                 when a structured signal says high risk (#153: the issue's
                                 `risk:high` label, or guidance that starts with `risk: high`), or
                                 when there is no context or label list to tell (fail closed);
                                 else exactly {work_type: spec} (rule 9, Qwen3-Coder). Prose in the
                                 issue or guidance ("high-risk", "risk high") never routes.
                                 L defaults to issue-labels.txt beside F (opencode-build-context.py)
  preflight --issue N [--context F] [--labels L] [--guidance G] [--runs-dir DIR]
                                 [--comments-json FILE ...]
                                 print model, predicted spec-run cost, prior spend and cap;
                                 exit 1 when prior plus predicted is above budget.issue_cap_usd
  build --log L --issue N --out-dir D [--usage U] [--run-url URL] [--opencode-exit RC]
                                 extract the worker's spec from L, normalize the harness-owned
                                 front matter fields, predict the build cost, run the checks and
                                 write D/spec-comment.md (a DRAFT comment, or a "no draft"
                                 comment listing the failures) and D/spec-meta.txt
  check-comment F --issue N      publish: re-check a comment file before posting it
  approve TEXT --approved-by WHO [--at ISO] [--over-target-ok]
                                 print TEXT (a draft spec) as the approved spec comment body;
                                 --over-target-ok (Michael only) sets over_target_approved_by:
                                 michael, which run start needs when the build prediction is over
                                 budget.issue_target_usd
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MARKER = "<!-- factory-spec v1 -->"
END = "<!-- end factory-spec -->"
DRAFT_TAG = "<!-- factory-spec-draft v1 -->"
FAILED_TAG = "<!-- factory-spec-draft-failed v1 -->"
SPEC_REPAIR_LOG_MARK = "----- spec lint repair attempt"
SPEC_MODEL_RULE = {"work_type": "spec"}
SPEC_MODEL_RULE_HIGH = {"work_type": "spec", "risk": "high"}
# #153: high risk only from a structured signal, never from prose in the issue or comments:
#   1. the issue carries the label RISK_HIGH_LABEL (labels come from the GitHub API, written by
#      opencode-build-context.py to issue-labels.txt, one per line), or
#   2. the /oc spec guidance STARTS with the token `risk: high` (or `risk:high`), as in
#      `/oc spec risk: high ...`; the same words later in the guidance are inert.
# Fails closed: no issue context, or no label list to check -> high (V4 Pro).
RISK_HIGH_LABEL = "risk:high"
GUIDANCE_HIGH_RE = re.compile(r"\Arisk:[ \t]*high(?![\w-])", re.I)
WORKER_COMPLEXITY = frozenset({"simple", "standard", "complex"})
WORKER_WORK_TYPE = frozenset({"code", "docs", "spec", "review", "data"})
LABEL_COMPLEXITY_RE = re.compile(r"^complexity:(simple|standard|complex)$", re.I)
LABEL_WORK_TYPE_RE = re.compile(r"^work_type:(code|docs|spec|review|data)$", re.I)
SPEC_META_BLOCK = re.compile(r"^```spec-meta\s*\n(.*?)^```[ \t]*$", re.M | re.S)
# Spec-run token prior when models.yaml has no token_priors.spec (owner-only file).
DEFAULT_SPEC_PRIOR = {"tokens_in": 150000, "tokens_cached_fraction": 0.80, "tokens_out": 12000}
DEFAULT_TARGET_USD = 0.15
DEFAULT_RUNS_DIR = ROOT / "factory" / "runs"
MAX_SPEC_BYTES = 40000
OWNED_FIELDS = ("issue", "status", "approved_by", "approved_at", "drafted_by", "model", "model_reason",
                "predicted_tokens_in", "predicted_tokens_cached", "predicted_tokens_out",
                "predicted_cost_usd", "budget_cap_usd", "price_table_version",
                "verification_fails_on_main")


def die(msg: str, code: int = 1) -> None:
    print(f"spec-draft: {msg}", file=sys.stderr)
    sys.exit(code)


def load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_issue_spend():
    return load("factory_issue_spend", "factory-issue-spend.py")


def load_comments_files(paths: list[str] | None) -> tuple[list, list[str]]:
    """Merge comment arrays from fixture files; return (comments, load errors)."""
    comments: list = []
    errors: list[str] = []
    for path in paths or []:
        p = Path(path)
        if not p.is_file():
            continue
        try:
            parsed = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            errors.append(f"invalid comments JSON {p.name}: {exc}")
            continue
        if not isinstance(parsed, list):
            errors.append(f"comments JSON {p.name} must be an array")
            continue
        comments.extend(parsed)
    return comments, errors


def models_data(path: Path) -> dict:
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def target_usd(data: dict) -> float:
    return float((data.get("budget") or {}).get("issue_target_usd", DEFAULT_TARGET_USD))


def issue_high_risk(context: str | None, guidance: str | None, labels: list[str] | None = None) -> bool:
    """Spec-run risk class (#153): the issue's risk:high label or a leading `risk: high` guidance
    token. No context or no label list -> high (fail closed). Prose is never read for risk."""
    if context is None or not context.strip() or labels is None:
        return True
    if any(label.strip().lower() == RISK_HIGH_LABEL for label in labels):
        return True
    return bool(GUIDANCE_HIGH_RE.match((guidance or "").strip()))


def spec_model(data: dict, high: bool = True) -> tuple[str, str]:
    want = SPEC_MODEL_RULE_HIGH if high else SPEC_MODEL_RULE
    for rule in data.get("routing_rules") or []:
        if (rule.get("when") or {}) == want:
            return str(rule["model"]), f"models.yaml rule {rule.get('rule')}"
    die(f"models.yaml has no routing rule with when: {want}")
    raise AssertionError


def price(data: dict, model: str) -> dict:
    for row in data.get("models") or []:
        if row.get("id") == model:
            return row
    die(f"model {model} not in models.yaml")
    raise AssertionError


def spec_run_prediction(data: dict, high: bool = True) -> tuple[str, float, float]:
    model, _ = spec_model(data, high)
    p = price(data, model)
    prior = (data.get("token_priors") or {}).get("spec") or DEFAULT_SPEC_PRIOR
    t_in = int(prior["tokens_in"])
    cached = int(round(t_in * float(prior["tokens_cached_fraction"])))
    out = int(prior["tokens_out"])
    usd = ((t_in - cached) * p["price_in_per_mtok"] + cached * p["price_cached_per_mtok"]
           + out * p["price_out_per_mtok"]) / 1e6
    cap = float((data.get("budget") or {}).get("issue_cap_usd", 1.0))
    return model, round(usd, 4), cap


# --- front matter, edited line by line (never a YAML dump: the worker's text stays as written)
def split_spec(spec: str) -> tuple[list[str], list[str], list[str]]:
    lines = spec.split("\n")
    if not lines or lines[0] != MARKER:
        raise ValueError("the spec must start with the factory-spec marker line")
    rest = lines[1:]
    while rest and not rest[0].strip():
        rest.pop(0)
    if rest and rest[0].strip() == "---":
        for i in range(1, len(rest)):
            if rest[i].strip() == "---":
                return [MARKER], rest[1:i], rest[i:]
        raise ValueError("front matter has no closing --- line")
    return [MARKER], [], rest


def set_field(fm: list[str], key: str, value: str) -> list[str]:
    out, done, skip = [], False, False
    for line in fm:
        if skip and (line.startswith(" ") or line.startswith("\t")):
            continue  # continuation lines of the old value
        skip = False
        if re.match(rf"^{re.escape(key)}:(\s|$)", line):
            if not done:
                out.append(f"{key}: {value}")
                done = True
            skip = True
            continue
        out.append(line)
    if not done:
        out.append(f"{key}: {value}")
    return out


def del_field(fm: list[str], key: str) -> list[str]:
    out, skip = [], False
    for line in fm:
        if skip and (line.startswith(" ") or line.startswith("\t")):
            continue
        skip = bool(re.match(rf"^{re.escape(key)}:(\s|$)", line))
        if not skip:
            out.append(line)
    return out


def get_field(fm: list[str], key: str) -> str:
    for line in fm:
        m = re.match(rf"^{re.escape(key)}:\s*(.*?)\s*(#.*)?$", line)
        if m:
            return m.group(1).strip("'\"")
    return ""


def read_label_list(path: str | None) -> list[str]:
    if not path or not Path(path).is_file():
        return []
    return [ln.strip() for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
            if ln.strip()]


def routing_hints_from_labels(labels: list[str]) -> tuple[str | None, str | None]:
    complexity: str | None = None
    work_type: str | None = None
    for label in labels:
        m = LABEL_COMPLEXITY_RE.match(label.strip())
        if m:
            complexity = m.group(1).lower()
        m = LABEL_WORK_TYPE_RE.match(label.strip())
        if m:
            work_type = m.group(1).lower()
    return complexity, work_type


def parse_spec_meta_block(tail: list[str]) -> tuple[dict[str, str], list[str]]:
    text = "\n".join(tail).lstrip("\n")
    if not text:
        return {}, tail
    m = SPEC_META_BLOCK.search(text)
    if not m:
        return {}, tail
    meta: dict[str, str] = {}
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            meta[key.strip()] = val.strip()
    rest = (text[: m.start()] + text[m.end() :]).strip("\n")
    return meta, (rest.split("\n") if rest else [])


def resolve_worker_routing(
    fm: list[str],
    meta_block: dict[str, str],
    labels: list[str],
) -> tuple[str | None, str | None, str | None]:
    """Return (complexity, work_type, error_message). Issue labels override the worker."""
    complexity = get_field(fm, "complexity") if fm else ""
    work_type = get_field(fm, "work_type") if fm else ""
    if not complexity and meta_block.get("complexity"):
        complexity = meta_block["complexity"].strip()
    if not work_type and meta_block.get("work_type"):
        work_type = meta_block["work_type"].strip()
    lc, lw = routing_hints_from_labels(labels)
    if lc:
        complexity = lc
    if lw:
        work_type = lw
    problems: list[str] = []
    if complexity not in WORKER_COMPLEXITY:
        problems.append(
            "the worker must declare complexity (simple|standard|complex) in YAML front matter "
            "or a ```spec-meta fence after the marker"
        )
    if work_type not in WORKER_WORK_TYPE:
        problems.append(
            "the worker must declare work_type (code|docs|spec|review|data) in YAML front matter "
            "or a ```spec-meta fence after the marker"
        )
    if problems:
        return None, None, "; ".join(problems)
    return complexity, work_type, None


def yq(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def section(spec: str, heading: str) -> str:
    m = re.search(rf"^##[ \t]+{re.escape(heading)}[ \t]*\n(.*?)(?=^##[ \t]|\Z)", spec, re.M | re.S)
    return m.group(1) if m else ""


def predict_build(spec: str, models: Path) -> tuple[dict | None, str]:
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(spec)
        tmp = f.name
    try:
        r = subprocess.run([sys.executable, str(HERE / "factory-predict-cost.py"), "--json", "--models", str(models), tmp],
                           capture_output=True, text=True)
    finally:
        Path(tmp).unlink(missing_ok=True)
    if r.returncode != 0:
        lines = (r.stderr or r.stdout or "").strip().splitlines()
        return None, lines[-1] if lines else f"exit {r.returncode}"
    return json.loads(r.stdout), ""


def title_from_context(context_path: str | None, issue: str) -> str:
    if context_path and Path(context_path).is_file():
        text = Path(context_path).read_text(encoding="utf-8", errors="replace")
        m = re.search(rf"^## Issue #{re.escape(str(issue))}:\s*(.+)$", text, re.M)
        if m and m.group(1).strip():
            return m.group(1).strip()
    return f"Issue #{issue}"


def assemble_spec(head: list[str], fm: list[str], tail: list[str]) -> str:
    return "\n".join(head + ["---"] + fm + tail)


def default_front_matter(issue: str, context_path: str | None, *, harness_risk: str) -> list[str]:
    title = title_from_context(context_path, issue)
    return [
        f"spec_version: 1",
        f"issue: {issue}",
        f"title: {yq(title)}",
        "status: draft",
        "complexity_reason: classified by the spec worker",
        f"risk: {harness_risk}",
        "model:",
        "model_override_reason:",
        "model_reason:",
        "predicted_tokens_in:",
        "predicted_tokens_cached:",
        "predicted_tokens_out:",
        "predicted_cost_usd:",
        "budget_cap_usd: 1.00",
        "price_table_version:",
        "approved_by: null",
        "approved_at: null",
        "drafted_by: oc-spec-run",
    ]


def fill_prediction(head: list[str], fm: list[str], tail: list[str], models: Path) -> tuple[list[str], list[str], dict | None, str]:
    """Route the build model and predict its cost (factory-predict-cost.py), then write those
    fields into the front matter by line edits. Returns (fm, prediction or None, error)."""
    if any(re.match(r"^model_override_reason:", ln) for ln in fm):
        fm = set_field(fm, "model_override_reason", "")
    pred, err = predict_build(assemble_spec(head, fm, tail), models)
    if pred is None:
        return fm, tail, None, err
    for key, val in (("model", pred["model"]), ("model_reason", yq(pred["model_reason"])),
                     ("predicted_tokens_in", str(pred["predicted_tokens_in"])),
                     ("predicted_tokens_cached", str(pred["predicted_tokens_cached"])),
                     ("predicted_tokens_out", str(pred["predicted_tokens_out"])),
                     ("predicted_cost_usd", f"{pred['predicted_cost_usd']:.4f}"),
                     ("budget_cap_usd", f"{float(pred['budget_cap_usd']):.2f}"),
                     ("price_table_version", yq(pred["price_table_version"]))):
        fm = set_field(fm, key, val)
    return fm, tail, pred, ""


def prose_without_code(text: str) -> str:
    """Drop fenced code blocks and inline `code` spans so literal markers may appear there (#149)."""
    # Fenced blocks first (```lang? ... ```), then single-line inline spans.
    out = re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", text, flags=re.M | re.S)
    out = re.sub(r"`[^`\n]+`", "", out)
    return out


def issue_body_from_context_path(context: str | None) -> str:
    if not context or not Path(context).is_file():
        return ""
    sc = load("spec_check", "factory-spec-check.py")
    return sc.issue_body_from_context(Path(context).read_text(encoding="utf-8", errors="replace"))


def checks(
    spec: str,
    issue: str,
    repo_root: Path | None = None,
    issue_context: str | None = None,
) -> list[str]:
    """Problems that stop a draft from being posted. Empty list = all checks passed."""
    sc = load("spec_check", "factory-spec-check.py")
    errors = list(
        sc.validate_text(
            sc.strip_comment_wrapper(spec),
            repo_root=repo_root or ROOT,
            issue_body=issue_body_from_context_path(issue_context) or None,
        )
    )
    if len(spec.encode()) > MAX_SPEC_BYTES:
        errors.append(f"spec is {len(spec.encode())} bytes (limit {MAX_SPEC_BYTES})")
    # HTML comments are banned in prose (template notes leak otherwise). Exact marker strings may
    # sit in backtick code spans or fenced code blocks so the build can copy them (#149).
    after_first = spec.split("\n", 1)[1] if "\n" in spec else ""
    if "<!--" in prose_without_code(after_first):
        errors.append(
            "HTML comments are not allowed in a draft (remove the template's <!-- --> notes; "
            "put literal markers inside backtick code spans or a fenced code block)"
        )
    if re.search(r"(?<![\w.`/@-])@[A-Za-z][\w-]*", spec):
        errors.append("@mentions are not allowed in a draft (the bot would notify people)")
    if END in spec or DRAFT_TAG in spec or FAILED_TAG in spec:
        errors.append("the spec contains a harness marker line")
    ver = section(spec, "Verification")
    block = re.search(r"^```(bash|sh)[ \t]*\n(.*?)^```[ \t]*$", ver, re.M | re.S)
    if not block or not block.group(2).strip():
        errors.append("## Verification has no ```bash block with commands")
    else:
        cmds = block.group(2)
        # Piping into head/tail/grep -q hides a failing left-hand command unless pipefail is on (#149).
        if re.search(r"\|\s*(head|tail|grep\b[^\n]*-q)", cmds) and "pipefail" not in cmds:
            errors.append(
                "## Verification pipes into head/tail/grep -q without pipefail "
                "(those mask exit codes; use set -o pipefail or print full output)"
            )
    if not re.search(r"expect", ver, re.I):
        errors.append("## Verification does not state the expected output")
    files = re.sub(r"\s+", "", section(spec, "Files"))
    if len(files) < 5:
        errors.append("## Files is empty")
    if not re.search(r"\S", section(spec, "Goal")):
        errors.append("## Goal is empty")
    return errors


# Who may approve, by the spec's risk class (Michael's decision, 2026-11-02; factory/specs/README.md):
# trivial or normal -> Grok Bot reviews and may approve (approved_by: grok-bot); high -> Michael only.
GROK_APPROVES = frozenset({"trivial", "normal"})


def reviewer(risk: str, complexity: str) -> tuple[str, str]:
    """(review, approval) lines for the draft comment, from the risk class only."""
    if risk in GROK_APPROVES:
        return f"Grok Bot (risk {risk})", f"Grok Bot may approve (risk {risk}; approved_by: grok-bot)"
    return f"Michael (risk {risk}), with Grok Bot's notes", f"Michael only (risk {risk}; approved_by: michael)"


def usage(path: str | None) -> tuple[str, float | None]:
    if not path or not Path(path).is_file():
        return "not captured", None
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    def m(label: str) -> str:
        r = re.search(rf"^- {re.escape(label)}: (.+)$", text, re.M)
        return r.group(1).strip() if r else "?"
    cost = re.search(r"^- OpenCode-reported cost: \$([0-9.]+)", text, re.M)
    toks = f"{m('Input tokens')} in / {m('Cache read')} cached / {m('Output tokens')} out"
    # #88: a session that ended early can leave empty stats; that is "not measured", never $0.
    if all(m(k) in ("0", "?") for k in ("Input tokens", "Output tokens")) and (not cost or float(cost.group(1)) == 0):
        return toks + " (session export empty)", None
    return toks, (float(cost.group(1)) if cost else None)


def extract(log_text: str) -> str | None:
    """Return the last complete factory-spec block, or None (fail closed).

    Brief text before the marker is ignored so a valid block still extracts (#358).
    A single outer markdown fence around a valid spec body is stripped (#360).
    Monologue-only output with no marker pair returns None.
    """
    clean = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", log_text).replace("\r", "")
    repair_mark = clean.rfind(SPEC_REPAIR_LOG_MARK)
    if repair_mark != -1:
        clean = clean[repair_mark:]
    start = clean.rfind(MARKER)
    if start == -1:
        return None
    end = clean.find(END, start)
    if end == -1:
        return None
    inner = strip_outer_fence(clean[start + len(MARKER):end])
    return MARKER + "\n" + inner.rstrip() + "\n"


def count_spec_blocks_after_repair(log_text: str) -> int:
    clean = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", log_text).replace("\r", "")
    repair_mark = clean.rfind(SPEC_REPAIR_LOG_MARK)
    if repair_mark == -1:
        return 0
    tail = clean[repair_mark:]
    return tail.count(MARKER)


# #360: Qwen sometimes wraps a valid spec in one outer markdown fence between the markers.
# Strip that single fence only. Monologue-only output with no marker pair still returns None.
OUTER_FENCE_OPEN = re.compile(r"^```(?:markdown|md|yaml)?[ \t]*$", re.I)
OUTER_FENCE_CLOSE = re.compile(r"^```[ \t]*$")


def normalize_body_only_yaml(head: list[str], fm: list[str], tail: list[str]) -> tuple[list[str], list[str], list[str]]:
    """If YAML front matter sits behind a stray outer fence (#360), re-split."""
    if fm:
        return head, fm, tail
    joined = "\n".join(tail).lstrip("\n")
    if not joined:
        return head, fm, tail
    stripped = strip_outer_fence(joined)
    if stripped.lstrip().startswith("---"):
        return split_spec(MARKER + "\n" + stripped.lstrip() + "\n")
    return head, fm, tail


def strip_outer_fence(inner: str) -> str:
    """Drop one outer ``` / ```markdown / ```md / ```yaml fence wrapping the spec body."""
    lines = inner.replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) >= 2 and OUTER_FENCE_OPEN.match(lines[0]) and OUTER_FENCE_CLOSE.match(lines[-1]):
        lines = lines[1:-1]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
    return "\n".join(lines)


def fence(text: str, limit: int) -> str:
    with tempfile.NamedTemporaryFile("w", delete=False, encoding="utf-8") as f:
        f.write(text)
        tmp = f.name
    try:
        return subprocess.run(["bash", str(HERE / "opencode-text-block.sh"), "fence", tmp, str(limit), "(no output)"],
                              capture_output=True, text=True, check=True).stdout
    finally:
        Path(tmp).unlink(missing_ok=True)


def over_target_line(predicted: float, target: float) -> str:
    """Top-of-spec line for a build prediction over budget.issue_target_usd (empty when not over)."""
    if predicted <= target:
        return ""
    return (f"**Over ${target:.2f} target: needs Michael's approval** (predicted build ${predicted:.4f}). "
            "Run start refuses `/oc` until the approved spec has `over_target_approved_by: michael` "
            "(`approve ... --approved-by michael --over-target-ok`).")


def run_high_risk(a: argparse.Namespace) -> bool:
    path = getattr(a, "context", None)
    context = Path(path).read_text(encoding="utf-8", errors="replace") if path and Path(path).is_file() else None
    lpath = getattr(a, "labels", None) or (str(Path(path).parent / "issue-labels.txt") if path else None)
    labels = None
    if lpath and Path(lpath).is_file():
        labels = [x for x in Path(lpath).read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()]
    return issue_high_risk(context, getattr(a, "guidance", None), labels)


def cmd_build(a: argparse.Namespace) -> int:
    verify_main = load("spec_verify_main", "opencode-spec-verify-main.py")
    provider_err = load("opencode_provider_error", "opencode-provider-error.py")
    base_dir = Path(a.base).resolve() if getattr(a, "base", None) else ROOT
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = models_data(Path(a.models))
    high = run_high_risk(a)
    run_model, rule = spec_model(data, high)
    _, predicted_run, cap = spec_run_prediction(data, high)
    target = target_usd(data)
    toks, run_cost = usage(a.usage)
    log_text = Path(a.log).read_text(encoding="utf-8", errors="replace") if Path(a.log).is_file() else ""
    lint_problems: list[str] = []
    verify_problems: list[str] = []
    other_problems: list[str] = []
    override = getattr(a, "override_spec", None)
    if override and Path(override).is_file():
        spec = Path(override).read_text(encoding="utf-8", errors="replace")
        if not spec.lstrip().startswith(MARKER):
            spec = MARKER + "\n" + spec.strip() + "\n"
    else:
        spec = extract(log_text)
    oe: int | None = None
    if a.opencode_exit is not None and str(a.opencode_exit).strip() != "":
        try:
            oe = int(a.opencode_exit)
        except ValueError:
            oe = None
    if spec is None:
        if oe not in (None, 0, 124):
            pprob = provider_err.provider_error_problem(log_text, oe)
            if pprob:
                other_problems.append(pprob)
            else:
                first = next((ln.strip() for ln in log_text.splitlines() if ln.strip()), "(empty log)")
                other_problems.append(f"OpenCode exited {oe} before the model ran: {first[:500]}")
        else:
            lint_problems.append(
                "the worker's output has no spec between the factory-spec marker line and the end marker line"
            )
    pred: dict | None = None
    verify_flag = "skipped"
    verify_warn = ""
    repair_blocks = count_spec_blocks_after_repair(log_text)
    fm: list[str] = []
    if spec is not None:
        spec, _ = verify_main.fix_expected_lines_in_verification(spec)
        try:
            head, fm, tail = split_spec(spec)
        except ValueError as exc:
            lint_problems.append(str(exc))
            spec = None
    if spec is not None:
        head, fm, tail = split_spec(spec)
        head, fm, tail = normalize_body_only_yaml(head, fm, tail)
        meta_block, tail = parse_spec_meta_block(tail)
        label_path = getattr(a, "labels", None)
        if not label_path:
            ctx = getattr(a, "context", None)
            if ctx:
                label_path = str(Path(ctx).parent / "issue-labels.txt")
        labels = read_label_list(label_path)
        complexity, work_type, routing_err = resolve_worker_routing(fm, meta_block, labels)
        harness_risk = "high" if high else "normal"
        if not fm:
            fm = default_front_matter(
                str(a.issue), getattr(a, "context", None), harness_risk=harness_risk
            )
        if routing_err:
            lint_problems.append(routing_err)
        else:
            fm = set_field(fm, "complexity", complexity or "")
            fm = set_field(fm, "work_type", work_type or "")
            if not get_field(fm, "complexity_reason"):
                fm = set_field(fm, "complexity_reason", "classified by the spec worker")
        spec = "\n".join(head + ["---"] + fm + ["---"] + tail)
        head, fm, tail = split_spec(spec)
        for key, val in (("issue", a.issue), ("status", "draft"), ("approved_by", "null"),
                         ("approved_at", "null"), ("drafted_by", "oc-spec-run")):
            fm = set_field(fm, key, val)
        fm = set_field(fm, "risk", harness_risk)
        fm = del_field(fm, "over_target_approved_by")  # only Michael's approval sets it
        if not routing_err:
            fm, tail, pred, err = fill_prediction(head, fm, tail, Path(a.models))
            if pred is None:
                lint_problems.append(f"factory-predict-cost.py refused the spec: {err}")
            spec = assemble_spec(head, fm, tail)
            build_root = Path(getattr(a, "base", str(ROOT))).resolve()
            lint_problems += checks(
                spec, a.issue, repo_root=build_root, issue_context=getattr(a, "context", None)
            )
            work_type_val = get_field(fm, "work_type")
            verify_flag, verr, verify_warn = verify_main.check_verify_main(
                spec, work_type_val, base_dir,
                timeout_s=int(getattr(a, "verify_timeout", 180) or 180))
            fm = set_field(fm, "verification_fails_on_main", verify_flag)
            spec = assemble_spec(head, fm, tail)
            if verr:
                verify_problems.append(verr)
        if not lint_problems and spec is not None:
            (out / "spec-lint-pass.md").write_text(spec.rstrip("\n") + "\n", encoding="utf-8")
    if run_cost is not None and run_cost > cap:
        other_problems.append(
            f"this spec run cost ${run_cost:.4f}, above the ${cap:.2f} cap; not posted as a draft"
        )
    problems = lint_problems + verify_problems + other_problems
    lint_status = "ok" if spec is not None and not lint_problems else "failed"
    failure_class = "none"
    if other_problems and all(p.startswith("provider_error:") for p in other_problems):
        failure_class = "provider_error"
    elif lint_problems:
        failure_class = "lint"
    elif verify_problems:
        failure_class = "verify"
    elif other_problems:
        failure_class = "other"
    run_line = (f"- Spec run: {run_model} ({rule}, set by the harness), tokens {toks}, cost "
                + (f"${run_cost:.4f} (OpenCode-reported)" if run_cost is not None else "not measured")
                + f"; predicted ${predicted_run:.4f}, target under ${target:.2f}, cap ${cap:.2f}"
                + (" (over target)" if run_cost is not None and run_cost > target else ""))
    run_url = f"- Run: {a.run_url}" if a.run_url else "- Run: (not given)"
    meta = {
        "issue": a.issue,
        "spec_run_cost_usd": "" if run_cost is None else f"{run_cost:.4f}",
        "verification_fails_on_main": verify_flag,
        "lint_status": lint_status,
        "failure_class": failure_class,
    }
    if repair_blocks > 1:
        meta["spec_repair_multiple_blocks"] = str(repair_blocks)
    if problems:
        if failure_class == "provider_error":
            lead = "**`/oc spec`: provider busy (not posted; not a spec lint failure).** Retry `/oc spec` later."
            body = [FAILED_TAG, lead, ""]
            body += [f"- {p.replace('provider_error: ', '', 1)}" for p in other_problems]
        else:
            body = [FAILED_TAG, "**`/oc spec`: no draft posted.** The worker's spec failed the harness checks:", ""]
            body += [f"- {p}" for p in problems]
        if verify_warn:
            body.append(f"- Verification on main warning: {verify_warn}")
        body += ["", run_line, run_url, "", "Worker output (model-written, unverified; the last 6000 bytes, defanged):", ""]
        body.append(fence(re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", log_text)[-6000:], 6000).rstrip("\n"))
        meta["status"] = "failed"
    else:
        risk, cx = get_field(fm, "risk"), get_field(fm, "complexity")
        review, approval = reviewer(risk, cx)
        over = over_target_line(pred["predicted_cost_usd"], target)
        body = [DRAFT_TAG] + ([over, ""] if over else []) + [
                "**DRAFT spec, not approved.** Written by the `/oc spec` worker (model-written). `/oc` ignores it: "
                "only an owner comment with `status: approved` counts.",
                "",
                f"- Review: {review}",
                f"- Approval: {approval}",
                "- To approve: the owner posts the approved copy, e.g. `python3 scripts/factory-approve-spec.py "
                f"{a.issue} <this comment's URL> --approved-by <who>` (Grok Bot runs it as the owner)",
                f"- Build run prediction (factory-predict-cost.py): {pred['model']}, ${pred['predicted_cost_usd']:.4f} "
                f"(cap ${float(pred['budget_cap_usd']):.2f})",
                "- Checks (scripts): factory-spec-check.py passed; five sections present; Verification has a bash block and expected output; "
                "concrete Files paths; no HTML comments in prose (code spans/fences OK)",
                f"- Verification on main (harness): verification_fails_on_main: {verify_flag}",
                *([] if not verify_warn else [f"- Verification on main warning: {verify_warn}"]),
                run_line, run_url]
        if risk == "high" and not high:
            body.append(f"- Note: the issue has no risk:high label, so this spec run used {run_model} ({rule}); "
                        "the spec says risk high. For a V4 Pro draft, add the risk:high label or re-run `/oc spec risk: high`.")
        body += ["", spec.rstrip("\n")]
        meta.update(status="draft", risk=risk, complexity=cx, reviewer=review.split(" ")[0],
                    build_predicted_usd=f"{pred['predicted_cost_usd']:.4f}")
        (out / "spec-draft.md").write_text(spec.rstrip("\n") + "\n", encoding="utf-8")
    (out / "spec-comment.md").write_text("\n".join(body) + "\n", encoding="utf-8")
    (out / "spec-meta.txt").write_text("".join(f"{k}={v}\n" for k, v in meta.items()), encoding="utf-8")
    problems_path = out / "spec-problems.txt"
    if problems:
        problems_path.write_text("\n".join(problems) + "\n", encoding="utf-8")
    if lint_problems:
        (out / "spec-lint-problems.txt").write_text("\n".join(lint_problems) + "\n", encoding="utf-8")
    print(f"spec-draft: {meta['status']}" + (f" ({len(problems)} problem(s))" if problems else ""))
    if problems:
        for prob in problems:
            print(f"spec-draft:   {prob}", file=sys.stderr)
    return 0


def cmd_check_comment(a: argparse.Namespace) -> int:
    text = Path(a.file).read_text(encoding="utf-8")
    if len(text.encode()) > 60000:
        die("comment is over 60000 bytes")
    first = text.split("\n", 1)[0]
    if first == FAILED_TAG:
        if MARKER in text:
            die("a no-draft comment must not contain the spec marker")
        return 0
    if first != DRAFT_TAG or text.count(MARKER) != 1:
        die("not a draft spec comment (tag on line 1, exactly one spec marker)")
    spec = text[text.index(MARKER):]
    head, fm, _ = split_spec(spec)
    if get_field(fm, "status") != "draft" or get_field(fm, "approved_by") not in ("null", "") \
            or get_field(fm, "issue") != str(a.issue) or get_field(fm, "drafted_by") != "oc-spec-run":
        die("draft front matter must say status: draft, approved_by: null, drafted_by: oc-spec-run, this issue")
    repo_root = a.repo_root.resolve() if a.repo_root is not None else None
    problems = checks(spec, str(a.issue), repo_root=repo_root)
    if problems:
        die("draft fails the checks: " + "; ".join(problems))
    return 0


def cmd_approve(a: argparse.Namespace) -> int:
    text = Path(a.text).read_text(encoding="utf-8").replace("\r\n", "\n")
    if MARKER not in text:
        die("no spec marker in the draft")
    spec = text[text.index(MARKER):].rstrip("\n") + "\n"
    head, fm, tail = split_spec(spec)
    if a.issue and get_field(fm, "issue") != str(a.issue):
        die(f"the spec is for issue {get_field(fm, 'issue')!r}, not #{a.issue}")
    who = a.approved_by.strip()
    risk, cx = get_field(fm, "risk"), get_field(fm, "complexity")
    if who == "grok-bot":
        if risk not in GROK_APPROVES:
            die(f"risk {risk}: only Michael approves high-risk specs (approved_by: michael)")
    elif who != "michael":
        die("approved_by must be grok-bot (trivial or normal risk) or michael")
    at = a.at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    for key, val in (("status", "approved"), ("approved_by", who), ("approved_at", yq(at))):
        fm = set_field(fm, key, val)
    fm, tail, pred, err = fill_prediction(head, fm, tail, Path(a.models))
    if pred is None:
        die(f"factory-predict-cost.py refused the spec: {err}")
    target = target_usd(models_data(Path(a.models)))
    fm = del_field(fm, "over_target_approved_by")
    if a.over_target_ok:
        if who != "michael":
            die("--over-target-ok is Michael's approval only (approved_by: michael)")
        if pred["predicted_cost_usd"] > target:
            fm = set_field(fm, "over_target_approved_by", "michael")
    elif pred["predicted_cost_usd"] > target:
        print(f"spec-draft: {over_target_line(pred['predicted_cost_usd'], target)}", file=sys.stderr)
    spec = assemble_spec(head, fm, tail)
    problems = checks(spec, get_field(fm, "issue"))
    if problems:
        die("spec fails the checks: " + "; ".join(problems))
    sys.stdout.write(spec.rstrip("\n") + "\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--models", default=str(ROOT / ".factory" / "models.yaml"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp_model = sub.add_parser("model")
    sp_model.add_argument("--context", help="issue-context.md (no context -> high risk, fail closed)")
    sp_model.add_argument("--labels", help="issue-labels.txt, one label per line (default: beside --context)")
    sp_model.add_argument("--guidance", default="", help="the /oc spec guidance text")
    sp_preflight = sub.add_parser("preflight")
    sp_preflight.add_argument("--issue", required=True, help="issue number (digits)")
    sp_preflight.add_argument("--context", help="issue-context.md (no context -> high risk, fail closed)")
    sp_preflight.add_argument("--labels", help="issue-labels.txt, one label per line (default: beside --context)")
    sp_preflight.add_argument("--guidance", default="", help="the /oc spec guidance text")
    sp_preflight.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR,
                              help="committed run-record JSON directory (default: factory/runs)")
    sp_preflight.add_argument("--comments-json", type=Path, action="append", default=None,
                              help="issue comments JSON (GitHub REST shape); repeatable; missing file ignored")
    b = sub.add_parser("build")
    b.add_argument("--context")
    b.add_argument("--labels", help="issue-labels.txt, one label per line (default: beside --context)")
    b.add_argument("--guidance", default="")
    b.add_argument("--log", required=True)
    b.add_argument("--issue", required=True)
    b.add_argument("--out-dir", required=True)
    b.add_argument("--usage")
    b.add_argument("--run-url", default="")
    b.add_argument("--opencode-exit", default="", help="opencode run exit code (non-124 failures)")
    b.add_argument(
        "--override-spec",
        default="",
        help="use this spec file instead of extracting from --log (lint-pass fallback)",
    )
    b.add_argument("--base", default=str(ROOT), help="git checkout to run Verification on main against")
    b.add_argument("--verify-timeout", type=int, default=180, help="seconds for verify-on-main (code specs)")
    c = sub.add_parser("check-comment")
    c.add_argument("file")
    c.add_argument("--issue", required=True)
    c.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Product checkout for Verification file paths (default: directory of this script's repo)",
    )
    p = sub.add_parser("approve")
    p.add_argument("text")
    p.add_argument("--approved-by", required=True)
    p.add_argument("--at")
    p.add_argument("--issue", default="")
    p.add_argument("--over-target-ok", action="store_true")
    a = ap.parse_args()
    if getattr(a, "issue", None) not in (None, "") and not str(a.issue).isdigit():
        die("issue must be digits")
    if a.cmd == "model":
        print(spec_model(models_data(Path(a.models)), run_high_risk(a))[0])
        return 0
    if a.cmd == "preflight":
        if not str(a.issue).isdigit():
            die("issue must be digits")
        issue = int(a.issue)
        high = run_high_risk(a)
        model, usd, cap = spec_run_prediction(models_data(Path(a.models)), high)
        comments, c_err = load_comments_files(
            [str(p) for p in (a.comments_json or [])]
        )
        for msg in c_err:
            print(f"warning: {msg}", file=sys.stderr)
        prior, warned = load_issue_spend().issue_prior_spend(issue, Path(a.runs_dir), comments)
        for w in warned:
            print(f"warning: {w}", file=sys.stderr)
        total = round(prior + usd, 4)
        print(f"model={model}\nrisk_class={'high' if high else 'not_high'}\n"
              f"predicted_spec_run_usd={usd:.4f}\nprior_spend_usd={prior:.4f}\ncap_usd={cap:.2f}")
        if prior >= cap or total > cap:
            die(
                f"prior spend ${prior:.4f} plus predicted spec-run ${usd:.4f} "
                f"(total ${total:.4f}) is at or over the ${cap:.2f} issue cap; refusing to run"
            )
        return 0
    return {"build": cmd_build, "check-comment": cmd_check_comment, "approve": cmd_approve}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
