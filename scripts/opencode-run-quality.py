#!/usr/bin/env python3
"""Score an /oc run against the factory good-run bar (#363).

Reads sanitized OpenCode session exports and/or factory run records. Never prints
session text, tool arguments, or secrets. Stdlib only. No network.

Live harness (after meter end):
  python3 scripts/opencode-run-quality.py --session-dir DIR --role spec|build|fix \\
      --out-md run-quality.md --out-json run-quality.json

Offline review:
  python3 scripts/opencode-run-quality.py --record factory/runs/gha-....json
  python3 scripts/opencode-run-quality.py --runs-dir factory/runs --streak 10
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OPENCODE_JSON = ROOT / "opencode.json"

ROLE_AGENTS = {
    "spec": "factory-spec",
    "build": "factory-build",
    "fix": "factory-fix",
}
DEFAULT_STEP_CAPS = {"spec": 14, "build": 28, "fix": 18}
ISSUE_TARGET_USD = 0.15
ISSUE_CAP_USD = 1.00
CACHE_HIT_TARGET = 0.50
SPEC_OUTPUT_TOKEN_BUDGET = 4000
BUILD_OUTPUT_TOKEN_BUDGET = 20000
NARRATION_TEXT_CHARS = 2000
STREAK_TARGET = 10

SUCCESS_OUTCOMES = {
    "spec": frozenset({"no_changes"}),
    "build": frozenset({"pr_opened"}),
    "fix": frozenset({"pr_updated"}),
    "code": frozenset({"pr_opened", "pr_updated"}),
    "docs": frozenset({"pr_opened", "pr_updated"}),
    "review": frozenset({"pr_opened", "pr_updated", "no_changes"}),
    "data": frozenset({"pr_opened", "pr_updated"}),
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def step_caps(opencode_json: Path | None) -> dict[str, int]:
    caps = dict(DEFAULT_STEP_CAPS)
    path = opencode_json or DEFAULT_OPENCODE_JSON
    if not path.is_file():
        return caps
    try:
        cfg = load_json(path)
    except (OSError, json.JSONDecodeError):
        return caps
    agents = cfg.get("agent") if isinstance(cfg, dict) else None
    if not isinstance(agents, dict):
        return caps
    for role, name in ROLE_AGENTS.items():
        agent = agents.get(name)
        if isinstance(agent, dict) and isinstance(agent.get("steps"), int):
            caps[role] = agent["steps"]
    return caps


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def score_session(export: dict[str, Any], role: str, caps: dict[str, int]) -> dict[str, Any]:
    info = export.get("info") if isinstance(export.get("info"), dict) else {}
    messages = export.get("messages") if isinstance(export.get("messages"), list) else []
    tokens = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}

    assistant_turns = 0
    tool_calls = 0
    steps = 0
    visible_text_chars = 0
    tool_errors = 0
    for message in messages:
        if not isinstance(message, dict):
            continue
        minfo = message.get("info") if isinstance(message.get("info"), dict) else {}
        role_name = minfo.get("role")
        parts = message.get("parts") if isinstance(message.get("parts"), list) else []
        if role_name == "assistant":
            assistant_turns += 1
        for part in parts:
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype == "step-start":
                steps += 1
            elif ptype == "tool":
                tool_calls += 1
                state = part.get("state") if isinstance(part.get("state"), dict) else {}
                if state.get("status") in {"error", "failed"}:
                    tool_errors += 1
            elif ptype == "text" and role_name == "assistant":
                text = part.get("text")
                if isinstance(text, str):
                    visible_text_chars += len(text)

    tokens_in = _int(tokens.get("input"))
    tokens_cached = _int(cache.get("read"))
    tokens_out = _int(tokens.get("output"))
    tokens_reasoning = _int(tokens.get("reasoning"))
    denom = tokens_in + tokens_cached
    cache_hit_rate = (tokens_cached / denom) if denom else None
    cap = caps.get(role, DEFAULT_STEP_CAPS.get(role, 28))
    narration = visible_text_chars >= NARRATION_TEXT_CHARS and tool_calls == 0
    hit_step_cap = steps >= cap > 0
    output_budget = SPEC_OUTPUT_TOKEN_BUDGET if role == "spec" else BUILD_OUTPUT_TOKEN_BUDGET

    checks = {
        "session_present": True,
        "used_tools": tool_calls > 0 or role == "spec",
        "no_monologue": not narration,
        "within_step_cap": not hit_step_cap,
        "output_within_budget": tokens_out <= output_budget or tokens_out == 0,
    }
    # Spec workers are read-only; tool use is optional. A spec run with zero tools
    # and a short final message can still be good.
    if role == "spec":
        checks["used_tools"] = True

    return {
        "role": role,
        "agent": info.get("agent"),
        "assistant_turns": assistant_turns,
        "steps": steps,
        "step_cap": cap,
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "visible_text_chars": visible_text_chars,
        "tokens_in": tokens_in,
        "tokens_cached": tokens_cached,
        "tokens_out": tokens_out,
        "tokens_reasoning": tokens_reasoning,
        "cache_hit_rate": cache_hit_rate,
        "cost_usd": info.get("cost"),
        "checks": checks,
        "session_good": all(checks.values()),
    }


def score_sessions(session_dir: Path, role: str, caps: dict[str, int]) -> dict[str, Any]:
    files = sorted(session_dir.glob("session-*.json")) if session_dir.is_dir() else []
    scored = []
    for path in files:
        try:
            data = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict):
            scored.append(score_session(data, role, caps))
    if not scored:
        return {
            "role": role,
            "sessions": 0,
            "session_good": False,
            "checks": {"session_present": False},
            "notes": "no sanitized session export found",
        }
    # One /oc run is one worker session; if several exported, score the last.
    primary = scored[-1]
    primary["sessions"] = len(scored)
    return primary


def infer_role(record: dict[str, Any]) -> str:
    work_type = record.get("work_type")
    if work_type == "spec":
        return "spec"
    outcome = record.get("outcome")
    if outcome == "pr_updated":
        return "fix"
    return "build"


def score_record(record: dict[str, Any], role: str | None = None) -> dict[str, Any]:
    role = role or infer_role(record)
    outcome = record.get("outcome")
    work_type = str(record.get("work_type") or "code")
    success_set = SUCCESS_OUTCOMES.get(role) or SUCCESS_OUTCOMES.get(work_type) or SUCCESS_OUTCOMES["code"]
    tokens_in = _int(record.get("tokens_in"))
    tokens_cached = _int(record.get("tokens_cached"))
    tokens_out = _int(record.get("tokens_out"))
    cache_hit_rate = (tokens_cached / tokens_in) if tokens_in else None
    cost_method = record.get("cost_method")
    actual = _float(record.get("actual_cost_usd"))
    spend = _float(record.get("issue_spend_to_date_usd"), actual)
    predicted = _float(record.get("predicted_cost_usd"))
    output_budget = SPEC_OUTPUT_TOKEN_BUDGET if role == "spec" else BUILD_OUTPUT_TOKEN_BUDGET

    checks = {
        "first_pass_success": outcome in success_set,
        "cost_recorded": cost_method not in {None, "", "not_measured"},
        "within_issue_cap": spend <= ISSUE_CAP_USD,
        "within_issue_target": actual <= ISSUE_TARGET_USD,
        "output_within_budget": tokens_out <= output_budget,
        "cache_hit": cache_hit_rate is None or cache_hit_rate >= CACHE_HIT_TARGET or tokens_in < 10000,
    }
    if role != "spec":
        checks["gate_passed"] = bool(record.get("gate_passed"))
    else:
        checks["gate_passed"] = True  # spec records skip the PR gate

    good = all(checks.values())
    return {
        "run_id": record.get("run_id"),
        "role": role,
        "work_type": work_type,
        "outcome": outcome,
        "model": record.get("model"),
        "tokens_in": tokens_in,
        "tokens_cached": tokens_cached,
        "tokens_out": tokens_out,
        "tokens_reasoning": _int(record.get("tokens_reasoning")),
        "cache_hit_rate": cache_hit_rate,
        "actual_cost_usd": actual,
        "predicted_cost_usd": predicted,
        "issue_spend_to_date_usd": spend,
        "duration_s": _int(record.get("duration_s")),
        "gate_passed": bool(record.get("gate_passed")),
        "checks": checks,
        "good": good,
    }


def load_records(runs_dir: Path) -> list[dict[str, Any]]:
    records = []
    if not runs_dir.is_dir():
        return records
    for path in sorted(runs_dir.glob("*.json")):
        try:
            data = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(data, dict) and data.get("run_id"):
            records.append(data)
    records.sort(key=lambda r: (str(r.get("ended_at") or ""), str(r.get("run_id") or "")))
    return records


def streak_report(records: list[dict[str, Any]], target: int) -> dict[str, Any]:
    scored = [score_record(r) for r in records]
    streak = 0
    for item in reversed(scored):
        if item["good"]:
            streak += 1
        else:
            break
    good_n = sum(1 for item in scored if item["good"])
    return {
        "runs": len(scored),
        "good": good_n,
        "good_rate": (good_n / len(scored)) if scored else None,
        "current_streak": streak,
        "streak_target": target,
        "streak_met": streak >= target,
        "latest": scored[-1] if scored else None,
    }


def markdown_session(score: dict[str, Any]) -> str:
    checks = score.get("checks") or {}
    lines = [
        "## Run quality (session)",
        "",
        f"- Role: {score.get('role')}",
        f"- Sessions scored: {score.get('sessions', 1 if score.get('session_good') is not None else 0)}",
        f"- Assistant turns: {score.get('assistant_turns', 'n/a')}",
        f"- Steps / cap: {score.get('steps', 'n/a')} / {score.get('step_cap', 'n/a')}",
        f"- Tool calls: {score.get('tool_calls', 'n/a')}",
        f"- Visible assistant text chars: {score.get('visible_text_chars', 'n/a')}",
        f"- Tokens in / cached / out: {score.get('tokens_in', 'n/a')} / {score.get('tokens_cached', 'n/a')} / {score.get('tokens_out', 'n/a')}",
        f"- Cache hit rate: {score.get('cache_hit_rate') if score.get('cache_hit_rate') is not None else 'n/a'}",
        f"- Session good: {'yes' if score.get('session_good') else 'no'}",
        "",
        "### Checks",
    ]
    for name, value in checks.items():
        lines.append(f"- {name}: {'pass' if value else 'fail'}")
    if score.get("notes"):
        lines.extend(["", str(score["notes"])])
    lines.append("")
    return "\n".join(lines)


def markdown_record(score: dict[str, Any]) -> str:
    checks = score.get("checks") or {}
    lines = [
        "## Run quality (record)",
        "",
        f"- Run ID: {score.get('run_id')}",
        f"- Role: {score.get('role')}",
        f"- Outcome: {score.get('outcome')}",
        f"- Good run: {'yes' if score.get('good') else 'no'}",
        f"- Cost USD: {score.get('actual_cost_usd')}",
        f"- Tokens in / cached / out: {score.get('tokens_in')} / {score.get('tokens_cached')} / {score.get('tokens_out')}",
        "",
        "### Checks",
    ]
    for name, value in checks.items():
        lines.append(f"- {name}: {'pass' if value else 'fail'}")
    lines.append("")
    return "\n".join(lines)


def markdown_streak(report: dict[str, Any]) -> str:
    rate = report.get("good_rate")
    rate_s = f"{rate:.0%}" if isinstance(rate, float) else "n/a"
    lines = [
        "## Good-run streak",
        "",
        f"- Runs scored: {report.get('runs')}",
        f"- Good runs: {report.get('good')} ({rate_s})",
        f"- Current streak: {report.get('current_streak')} / {report.get('streak_target')}",
        f"- Streak target met: {'yes' if report.get('streak_met') else 'no'}",
        "",
    ]
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any], markdown: str, out_md: Path | None, out_json: Path | None) -> None:
    if out_json:
        out_json.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if out_md:
        out_md.write_text(markdown, encoding="utf-8")
    sys.stdout.write(markdown)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-dir", type=Path)
    parser.add_argument("--session", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--runs-dir", type=Path)
    parser.add_argument("--role", choices=sorted(ROLE_AGENTS))
    parser.add_argument("--opencode-json", type=Path, default=DEFAULT_OPENCODE_JSON)
    parser.add_argument("--streak", type=int, default=STREAK_TARGET)
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    caps = step_caps(args.opencode_json)
    payload: dict[str, Any] = {}
    markdown = ""

    if args.session or args.session_dir:
        role = args.role or "build"
        if args.session:
            try:
                data = load_json(args.session)
            except (OSError, json.JSONDecodeError) as exc:
                print(f"opencode-run-quality: cannot read session: {exc}", file=sys.stderr)
                return 2
            if not isinstance(data, dict):
                print("opencode-run-quality: session export must be a JSON object", file=sys.stderr)
                return 2
            session_score = score_session(data, role, caps)
            session_score["sessions"] = 1
        else:
            session_score = score_sessions(args.session_dir, role, caps)
        payload["session"] = session_score
        markdown += markdown_session(session_score)

    if args.record:
        try:
            record = load_json(args.record)
        except (OSError, json.JSONDecodeError) as exc:
            print(f"opencode-run-quality: cannot read record: {exc}", file=sys.stderr)
            return 2
        if not isinstance(record, dict):
            print("opencode-run-quality: record must be a JSON object", file=sys.stderr)
            return 2
        record_score = score_record(record, args.role)
        payload["record"] = record_score
        markdown += markdown_record(record_score)

    if args.runs_dir:
        report = streak_report(load_records(args.runs_dir), args.streak)
        payload["streak"] = report
        markdown += markdown_streak(report)

    if not payload:
        parser.print_help()
        return 2

    if args.json:
        text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
        if args.out_json:
            args.out_json.write_text(text, encoding="utf-8")
        if args.out_md:
            args.out_md.write_text(markdown, encoding="utf-8")
        sys.stdout.write(text)
        return 0

    write_outputs(payload, markdown, args.out_md, args.out_json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
