#!/usr/bin/env python3
"""Score an /oc run against Michael's Good Run Scorecard (#363, trimmed #397).

Reads sanitized OpenCode session exports and/or factory run records. Never prints
session text, tool arguments, or secrets. Stdlib only. No network. Scoring is
measurement only: a missed target never fails the worker.

A run counts as clean only when hard gates pass: no loop, surgical diff, PR/outcome
success, cost recorded, and spend ≤ $0.15. Cache, job time, token budget, predicted-cost
ratio, harness repair retries, and step-cap hits are diagnostics only.

Live harness (after meter end):
  python3 scripts/opencode-run-quality.py --session-dir "$OC_RECORD_DIR/usage" \\
      --record-dir "$OC_RECORD_DIR" --role spec|build|fix \\
      --out-md run-quality.md --out-json run-quality.json

Offline review:
  python3 scripts/opencode-run-quality.py --record factory/runs/gha-....json
  python3 scripts/opencode-run-quality.py --runs-dir factory/runs --json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
DEFAULT_OPENCODE_JSON = ROOT / "opencode.json"

ROLE_AGENTS = {
    "spec": "factory-spec",
    "build": "factory-build",
    "fix": "factory-fix",
}
DEFAULT_STEP_CAPS = {"spec": 14, "build": 28, "fix": 18}
ISSUE_TARGET_USD = 0.15
ISSUE_CAP_USD = 1.00
PREDICTED_COST_MULTIPLIER = 2.0
CACHE_HIT_TARGET = 0.50
# Billed output (completion + reasoning) per build/fix run; see docs/RUN_QUALITY.md.
OUTPUT_TOKEN_BUDGET = 16000
SPEC_JOB_SECONDS = 120
BUILD_JOB_SECONDS = 240
NARRATION_TEXT_CHARS = 2000
STREAK_TARGET = 10
ROLLING_BUILD_WINDOW = 20
MERGEABLE_PR_RATE_TARGET = 0.80
MEDIAN_MERGED_COST_TARGET_USD = 0.10
STAY_MERGED_DAYS = 30
STAY_MERGED_RATE_TARGET = 0.95
PR_OUTCOMES = frozenset({"pr_opened", "pr_updated"})
REVERT_PR_RE = re.compile(r"revert.*#\s*(\d+)\b", re.IGNORECASE)
EDIT_TOOLS = frozenset({"edit", "write", "apply_patch"})
HIGH_OUTPUT_TOKENS = 8000
REPAIR_USER_MARKERS = (
    "The previous spec draft failed harness lint",
    "Stop reading. Output the complete spec now",
    "Harness verification failed after your session",
)

SUCCESS_OUTCOMES = {
    "spec": frozenset({"no_changes"}),
    "build": frozenset({"pr_opened"}),
    "fix": frozenset({"pr_updated"}),
    "code": frozenset({"pr_opened"}),
    "docs": frozenset({"pr_opened"}),
    "review": frozenset({"pr_opened", "no_changes"}),
    "data": frozenset({"pr_opened"}),
}

PATCH_PATH_RE = re.compile(r"^diff --git a/(.+) b/(.+)$")
BACKTICK_PATH_RE = re.compile(r"`([^`]+)`")
RUN_ATTEMPT_RE = re.compile(r"^gha-[0-9]+-([0-9]+)$")

# Streak / session_good (#397): bad PR, loop, unsafe diff, or cost > $0.15 only.
HARD_GATES = frozenset({
    "session_present",
    "no_loops",
    "surgical_diff",
    "gate_passed",
    "first_pass_success",
    "cost_recorded",
    "within_issue_target",
})


def passes_hard_gates(checks: dict[str, bool]) -> bool:
    if not checks:
        return False
    for name, ok in checks.items():
        if name in HARD_GATES and not ok:
            return False
    return True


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


def job_budget_s(role: str) -> int:
    return SPEC_JOB_SECONDS if role == "spec" else BUILD_JOB_SECONDS


def cache_hit_rate(tokens_in: int, tokens_cached: int) -> float | None:
    if tokens_in <= 0:
        return None
    return tokens_cached / tokens_in


def cache_hit_ok(rate: float | None, tokens_in: int) -> bool:
    if tokens_in <= 0 or rate is None:
        return True
    return rate >= CACHE_HIT_TARGET


def cost_within_predicted(actual: float, predicted: float) -> bool:
    if predicted <= 0:
        return True
    return actual <= predicted * PREDICTED_COST_MULTIPLIER


def billed_output_tokens(tokens: dict[str, Any]) -> tuple[int, int]:
    """Return (tokens_out billed, tokens_reasoning) from session token block."""
    raw_out = _int(tokens.get("output"))
    tokens_reasoning = _int(tokens.get("reasoning"))
    return raw_out + tokens_reasoning, tokens_reasoning


def session_created_ms(export: dict[str, Any]) -> int:
    info = export.get("info") if isinstance(export.get("info"), dict) else {}
    time_obj = info.get("time") if isinstance(info.get("time"), dict) else {}
    created = time_obj.get("created")
    if isinstance(created, int):
        return created
    return 0


def session_duration_from_export(export: dict[str, Any]) -> int | None:
    info = export.get("info") if isinstance(export.get("info"), dict) else {}
    time_obj = info.get("time") if isinstance(info.get("time"), dict) else {}
    created = time_obj.get("created")
    updated = time_obj.get("updated")
    if isinstance(created, int) and isinstance(updated, int) and updated >= created:
        # OpenCode session exports use millisecond timestamps.
        return max(0, int((updated - created) // 1000))
    return None


def parse_iso(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def duration_from_clock(record_dir: Path | None) -> int | None:
    if record_dir is None:
        return None
    clock = record_dir / "run-clock.json"
    if not clock.is_file():
        return None
    try:
        data = load_json(clock)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    wall = data.get("agent_wall_s")
    if isinstance(wall, int) and wall >= 0:
        return wall
    if isinstance(wall, str) and wall.isdigit():
        return int(wall)
    started = parse_iso(data.get("started_at"))
    ended = parse_iso(data.get("ended_at"))
    if started is None or ended is None:
        return None
    return max(0, int((ended - started).total_seconds()))


def _start_json_candidates(record_dir: Path | None) -> list[Path]:
    candidates: list[Path] = []
    art = os.environ.get("OC_ARTIFACT_DIR", "").strip()
    if art:
        candidates.append(Path(art) / "run-start.json")
    if record_dir is not None:
        candidates.append(record_dir / "run-start.json")
    return candidates


def verify_repair_attempts(record_dir: Path | None) -> int:
    for start in _start_json_candidates(record_dir):
        if not start.is_file():
            continue
        try:
            data = load_json(start)
        except (OSError, json.JSONDecodeError):
            continue
        attempts = data.get("verify_repair_attempts")
        if isinstance(attempts, int) and attempts > 0:
            return int(attempts)
    return 0


def spec_repair_attempts(record_dir: Path | None) -> int:
    for start in _start_json_candidates(record_dir):
        if not start.is_file():
            continue
        try:
            data = load_json(start)
        except (OSError, json.JSONDecodeError):
            continue
        attempts = data.get("spec_repair_attempts")
        if isinstance(attempts, int) and attempts > 0:
            return int(attempts)
    return 0


def harness_retry_attempts(record_dir: Path | None) -> int:
    return max(verify_repair_attempts(record_dir), spec_repair_attempts(record_dir))


def run_attempt(record: dict[str, Any] | None = None) -> int:
    env_attempt = os.environ.get("GITHUB_RUN_ATTEMPT")
    if env_attempt and env_attempt.isdigit():
        return int(env_attempt)
    if record:
        match = RUN_ATTEMPT_RE.match(str(record.get("run_id") or ""))
        if match:
            return int(match.group(1))
    return 1


def _classifier():
    path = HERE / "factory-classify-failure.py"
    spec = importlib.util.spec_from_file_location("factory_classify_failure", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def session_is_loop(session_dir: Path | None, export: dict[str, Any] | None = None) -> bool:
    if session_dir is not None:
        mod = _classifier()
        if mod is not None and hasattr(mod, "inspect_sessions"):
            state = mod.inspect_sessions(session_dir)
            if state is True:
                return True
    if not isinstance(export, dict):
        return False
    info = export.get("info") if isinstance(export.get("info"), dict) else {}
    tokens = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
    high = _int(tokens.get("output")) >= HIGH_OUTPUT_TOKENS
    saw_edit = False
    messages = export.get("messages") if isinstance(export.get("messages"), list) else []
    for message in messages:
        if not isinstance(message, dict):
            continue
        minfo = message.get("info") if isinstance(message.get("info"), dict) else {}
        if str(minfo.get("role") or "") == "assistant" and str(minfo.get("finish") or "") == "length":
            high = True
        parts = message.get("parts") if isinstance(message.get("parts"), list) else []
        for part in parts:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool" and str(part.get("tool") or "") in EDIT_TOOLS:
                saw_edit = True
            if part.get("type") == "step-finish" and str(part.get("reason") or "") == "length":
                high = True
    return bool(high and not saw_edit)


def repeated_identical_tool_calls(export: dict[str, Any]) -> bool:
    """True when the same tool+arguments repeats 3+ times in a row (real loop, not step cap)."""
    messages = export.get("messages") if isinstance(export.get("messages"), list) else []
    streak = 0
    last_sig: tuple[str, str] | None = None

    def tool_sig(part: dict[str, Any]) -> tuple[str, str] | None:
        name = str(part.get("tool") or part.get("name") or "")
        if not name:
            return None
        state = part.get("state") if isinstance(part.get("state"), dict) else {}
        ih = state.get("input_hash")
        if ih is not None and str(ih).strip():
            return name, str(ih)
        args = part.get("arguments")
        if args is None:
            args = part.get("input")
        if args is None:
            args = state.get("input")
        if isinstance(args, dict) and args.get("redacted"):
            args = None
        if not isinstance(args, (dict, list, str, int, float, bool)) and args is not None:
            args = str(args)
        try:
            payload = json.dumps(args, sort_keys=True, default=str) if args is not None else ""
        except (TypeError, ValueError):
            payload = repr(args)
        return name, payload

    for message in messages:
        if not isinstance(message, dict):
            continue
        parts = message.get("parts") if isinstance(message.get("parts"), list) else []
        for part in parts:
            if not isinstance(part, dict) or part.get("type") != "tool":
                continue
            sig = tool_sig(part)
            if sig is None:
                continue
            if sig == last_sig:
                streak += 1
            else:
                streak = 1
                last_sig = sig
            if streak >= 3:
                return True
    return False


def spec_file_paths(spec_text: str) -> set[str]:
    paths: set[str] = set()
    in_files = False
    for line in spec_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("## Files"):
            in_files = True
            continue
        if in_files and stripped.startswith("## "):
            break
        if not in_files:
            continue
        for raw in BACKTICK_PATH_RE.findall(stripped):
            path = raw.strip().lstrip("./")
            if path and "*" not in path and "?" not in path:
                paths.add(path)
        low = stripped.lower()
        if low.startswith("- create:") or low.startswith("- read first:") or low.startswith("- edit:"):
            path = stripped.split(":", 1)[1].strip().strip("`").strip().lstrip("./")
            if path:
                paths.add(path)
    return paths


def patch_changed_paths(patch_text: str) -> set[str]:
    paths: set[str] = set()
    for line in patch_text.splitlines():
        match = PATCH_PATH_RE.match(line)
        if match:
            paths.add(match.group(2).lstrip("./"))
            continue
        if line.startswith("+++ b/"):
            paths.add(line[6:].strip().lstrip("./"))
    paths.discard("/dev/null")
    return paths


def surgical_diff(
    spec_path: Path | None,
    patch_path: Path | None,
    issue: str = "",
) -> tuple[bool | None, list[str]]:
    if spec_path is None or patch_path is None:
        return None, []
    if not spec_path.is_file() or not patch_path.is_file():
        return None, []
    try:
        scope_path = HERE / "factory-file-scope.py"
        spec = importlib.util.spec_from_file_location("factory_file_scope", scope_path)
        if spec is None or spec.loader is None:
            return None, []
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        extra_patch_paths = mod.extra_patch_paths

        spec_text = spec_path.read_text(encoding="utf-8")
        patch_text = patch_path.read_text(encoding="utf-8", errors="replace")
        extra = extra_patch_paths(spec_text, patch_text, issue)
    except OSError:
        return None, []
    return (not extra), extra


def score_session(
    export: dict[str, Any],
    role: str,
    caps: dict[str, int],
    *,
    session_dir: Path | None = None,
    duration_s: int | None = None,
    surgical: bool | None = None,
) -> dict[str, Any]:
    info = export.get("info") if isinstance(export.get("info"), dict) else {}
    messages = export.get("messages") if isinstance(export.get("messages"), list) else []
    tokens = info.get("tokens") if isinstance(info.get("tokens"), dict) else {}
    cache = tokens.get("cache") if isinstance(tokens.get("cache"), dict) else {}

    counts = count_session_messages(messages)
    assistant_turns = counts["assistant_turns"]
    tool_calls = counts["tool_calls"]
    steps = counts["steps"]
    visible_text_chars = counts["visible_text_chars"]
    tool_errors = counts["tool_errors"]

    raw_in = _int(tokens.get("input"))
    tokens_cached = _int(cache.get("read"))
    tokens_write = _int(cache.get("write"))
    tokens_in = raw_in + tokens_cached + tokens_write
    tokens_out, tokens_reasoning = billed_output_tokens(tokens)
    hit = cache_hit_rate(tokens_in, tokens_cached)
    cap = caps.get(role, DEFAULT_STEP_CAPS.get(role, 28))
    narration = visible_text_chars >= NARRATION_TEXT_CHARS and tool_calls == 0
    hit_step_cap = steps >= cap > 0
    looped = (
        session_is_loop(session_dir, export)
        or narration
        or repeated_identical_tool_calls(export)
    )
    budget_s = job_budget_s(role)

    retry_attempts = harness_retry_attempts(session_dir.parent if session_dir else None)
    checks = {
        "session_present": True,
        "used_tools": tool_calls > 0 or role == "spec",
        "no_loops": not looped,
        "within_step_cap": not hit_step_cap,
        "output_within_budget": tokens_out <= OUTPUT_TOKEN_BUDGET or tokens_out == 0,
        "cache_hit": cache_hit_ok(hit, tokens_in),
        "within_job_time": duration_s is None or duration_s <= budget_s,
        "zero_retries": run_attempt() <= 1 and retry_attempts == 0,
    }
    if role == "spec":
        checks["used_tools"] = True
        checks["surgical_diff"] = True
    elif surgical is None:
        checks["surgical_diff"] = True
    else:
        checks["surgical_diff"] = surgical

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
        "cache_hit_rate": hit,
        "cost_usd": info.get("cost"),
        "duration_s": duration_s,
        "checks": checks,
        "session_good": passes_hard_gates(checks),
    }


def count_session_messages(messages: list[Any]) -> dict[str, int]:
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
    return {
        "assistant_turns": assistant_turns,
        "tool_calls": tool_calls,
        "steps": steps,
        "visible_text_chars": visible_text_chars,
        "tool_errors": tool_errors,
    }


def repair_split_index(messages: list[Any]) -> int | None:
    for idx, message in enumerate(messages):
        if not isinstance(message, dict):
            continue
        minfo = message.get("info") if isinstance(message.get("info"), dict) else {}
        if minfo.get("role") != "user":
            continue
        parts = message.get("parts") if isinstance(message.get("parts"), list) else []
        text = "\n".join(
            part.get("text") for part in parts
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
        )
        if any(marker in text for marker in REPAIR_USER_MARKERS):
            return idx
    return None


def sole_session_breakdown(
    export: dict[str, Any],
    score: dict[str, Any],
    repair_attempts: int,
) -> list[dict[str, Any]]:
    full_row = {
        "label": "initial",
        "agent": score.get("agent"),
        "assistant_turns": score.get("assistant_turns"),
        "tool_calls": score.get("tool_calls"),
        "tokens_out": score.get("tokens_out"),
        "tokens_reasoning": score.get("tokens_reasoning"),
        "duration_s": score.get("duration_s"),
        "session_good": score.get("session_good"),
    }
    if repair_attempts <= 0:
        return [full_row]
    messages = export.get("messages") if isinstance(export.get("messages"), list) else []
    split = repair_split_index(messages)
    if split is None:
        return [full_row]
    rows = []
    for label, chunk in (("initial", messages[:split]), ("repair", messages[split:])):
        c = count_session_messages(chunk)
        rows.append({
            "label": label,
            "agent": score.get("agent"),
            "assistant_turns": c["assistant_turns"],
            "tool_calls": c["tool_calls"],
            "duration_s": score.get("duration_s"),
            "session_good": score.get("session_good"),
        })
    return rows


def session_labels(count: int) -> list[str]:
    if count == 1:
        return ["initial"]
    if count == 2:
        return ["initial", "repair"]
    return [f"session_{idx}" for idx in range(1, count + 1)]


def aggregate_session_scores(
    parts: list[tuple[str, dict[str, Any]]],
    role: str,
    *,
    duration_s: int | None,
    repair_attempts: int,
) -> dict[str, Any]:
    labels = session_labels(len(parts))
    breakdown: list[dict[str, Any]] = []
    total_turns = 0
    total_steps = 0
    total_tools = 0
    total_tool_errors = 0
    total_visible = 0
    total_in = 0
    total_cached = 0
    total_out = 0
    total_reasoning = 0
    total_duration = 0
    total_cost = 0.0
    cost_known = False
    duration_known = 0
    step_cap = parts[0][1].get("step_cap") if parts else None

    for label, score in zip(labels, (p[1] for p in parts), strict=True):
        breakdown.append(
            {
                "label": label,
                "agent": score.get("agent"),
                "assistant_turns": score.get("assistant_turns"),
                "tool_calls": score.get("tool_calls"),
                "tokens_out": score.get("tokens_out"),
                "tokens_reasoning": score.get("tokens_reasoning"),
                "duration_s": score.get("duration_s"),
                "session_good": score.get("session_good"),
            }
        )
        total_turns += _int(score.get("assistant_turns"))
        total_steps += _int(score.get("steps"))
        total_tools += _int(score.get("tool_calls"))
        total_tool_errors += _int(score.get("tool_errors"))
        total_visible += _int(score.get("visible_text_chars"))
        total_in += _int(score.get("tokens_in"))
        total_cached += _int(score.get("tokens_cached"))
        total_out += _int(score.get("tokens_out"))
        total_reasoning += _int(score.get("tokens_reasoning"))
        session_dur = score.get("duration_s")
        if isinstance(session_dur, int) and session_dur >= 0:
            total_duration += session_dur
            duration_known += 1
        raw_cost = score.get("cost_usd")
        if isinstance(raw_cost, (int, float)):
            total_cost += float(raw_cost)
            cost_known = True

    hit = cache_hit_rate(total_in, total_cached)
    budget_s = job_budget_s(role)
    run_duration = duration_s
    if duration_known == len(parts) and len(parts) > 1:
        run_duration = total_duration

    any_looped = any(not (p[1].get("checks") or {}).get("no_loops", True) for p in parts)
    any_step_cap = any(not (p[1].get("checks") or {}).get("within_step_cap", True) for p in parts)
    all_used_tools = all((p[1].get("checks") or {}).get("used_tools", True) for p in parts)

    checks = {
        "session_present": True,
        "used_tools": all_used_tools or role == "spec",
        "no_loops": not any_looped,
        "within_step_cap": not any_step_cap,
        "output_within_budget": total_out <= OUTPUT_TOKEN_BUDGET or total_out == 0,
        "cache_hit": cache_hit_ok(hit, total_in),
        "within_job_time": run_duration is None or run_duration <= budget_s,
        "zero_retries": run_attempt() <= 1 and repair_attempts == 0,
    }
    if role == "spec":
        checks["used_tools"] = True
        checks["surgical_diff"] = True
    else:
        surgical_vals = [(p[1].get("checks") or {}).get("surgical_diff") for p in parts]
        if all(v is True for v in surgical_vals):
            checks["surgical_diff"] = True
        elif any(v is False for v in surgical_vals):
            checks["surgical_diff"] = False
        else:
            checks["surgical_diff"] = True

    last = parts[-1][1]
    merged: dict[str, Any] = {
        "role": role,
        "agent": last.get("agent"),
        "assistant_turns": total_turns,
        "steps": total_steps,
        "step_cap": step_cap,
        "tool_calls": total_tools,
        "tool_errors": total_tool_errors,
        "visible_text_chars": total_visible,
        "tokens_in": total_in,
        "tokens_cached": total_cached,
        "tokens_out": total_out,
        "tokens_reasoning": total_reasoning,
        "cache_hit_rate": hit,
        "cost_usd": round(total_cost, 6) if cost_known else None,
        "duration_s": run_duration,
        "checks": checks,
        "session_good": passes_hard_gates(checks),
        "sessions": len(parts),
        "session_breakdown": breakdown,
    }
    return merged


def score_sessions(
    session_dir: Path,
    role: str,
    caps: dict[str, int],
    *,
    duration_s: int | None = None,
    surgical: bool | None = None,
) -> dict[str, Any]:
    files = list(session_dir.glob("session-*.json")) if session_dir.is_dir() else []
    scored_parts: list[tuple[int, str, dict[str, Any], dict[str, Any]]] = []
    repair_attempts = harness_retry_attempts(session_dir.parent if session_dir else None)
    for path in files:
        try:
            data = load_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        session_dur = session_duration_from_export(data)
        if session_dur is None and len(files) == 1:
            session_dur = duration_s
        score = score_session(
            data,
            role,
            caps,
            session_dir=session_dir,
            duration_s=session_dur,
            surgical=surgical,
        )
        scored_parts.append((session_created_ms(data), path.name, data, score))

    scored_parts.sort(key=lambda row: (row[0], row[1]))
    parts = [(row[1], row[3]) for row in scored_parts]

    if not parts:
        return {
            "role": role,
            "sessions": 0,
            "session_good": False,
            "checks": {"session_present": False},
            "notes": "no sanitized session export found",
        }

    if len(parts) == 1:
        sole_export = scored_parts[0][2]
        sole = parts[0][1]
        sole["checks"] = dict(sole.get("checks") or {})
        sole["checks"]["zero_retries"] = run_attempt() <= 1 and repair_attempts == 0
        sole["session_good"] = passes_hard_gates(sole["checks"])
        sole["sessions"] = 1
        sole["session_breakdown"] = sole_session_breakdown(sole_export, sole, repair_attempts)
        return sole

    return aggregate_session_scores(parts, role, duration_s=duration_s, repair_attempts=repair_attempts)


def infer_role(record: dict[str, Any]) -> str:
    work_type = record.get("work_type")
    if work_type == "spec":
        return "spec"
    outcome = record.get("outcome")
    if outcome == "pr_updated":
        return "fix"
    return "build"


def score_record(
    record: dict[str, Any],
    role: str | None = None,
    *,
    surgical: bool | None = None,
) -> dict[str, Any]:
    role = role or infer_role(record)
    outcome = record.get("outcome")
    work_type = str(record.get("work_type") or "code")
    success_set = SUCCESS_OUTCOMES.get(role) or SUCCESS_OUTCOMES.get(work_type) or SUCCESS_OUTCOMES["code"]
    tokens_in = _int(record.get("tokens_in"))
    tokens_cached = _int(record.get("tokens_cached"))
    tokens_out = _int(record.get("tokens_out"))
    tokens_reasoning = _int(record.get("tokens_reasoning"))
    if tokens_reasoning and tokens_out < tokens_reasoning:
        # Older records may store raw completion in tokens_out; prefer billed total.
        tokens_out = tokens_out + tokens_reasoning
    hit = cache_hit_rate(tokens_in, tokens_cached)
    cost_method = record.get("cost_method")
    actual = _float(record.get("actual_cost_usd"))
    spend = _float(record.get("issue_spend_to_date_usd"), actual)
    predicted = _float(record.get("predicted_cost_usd"))
    duration_s = _int(record.get("duration_s"))
    attempt = run_attempt(record)
    notes = str(record.get("notes") or "")
    looped = "repetition_loop" in notes or "repetition loop" in notes.lower()

    repair_attempts = max(
        _int(record.get("verify_repair_attempts")),
        _int(record.get("spec_repair_attempts")),
    )
    first_push = outcome in success_set and role != "fix"
    checks = {
        "pass_at_1": first_push
        and attempt <= 1
        and not record.get("escalated_from")
        and repair_attempts == 0,
        "zero_fix_rounds": outcome != "pr_updated" and role != "fix",
        "first_pass_success": first_push,
        "cost_recorded": cost_method not in {None, "", "not_measured"},
        "within_issue_cap": spend <= ISSUE_CAP_USD,
        "within_issue_target": spend <= ISSUE_TARGET_USD and actual <= ISSUE_TARGET_USD,
        "within_predicted_cost": cost_within_predicted(actual, predicted),
        "output_within_budget": tokens_out <= OUTPUT_TOKEN_BUDGET,
        "cache_hit": cache_hit_ok(hit, tokens_in),
        "no_loops": not looped,
        "within_job_time": duration_s <= job_budget_s(role),
        "surgical_diff": True if surgical is None else surgical,
    }
    if role != "spec":
        checks["gate_passed"] = bool(record.get("gate_passed"))
        checks["pr_green_first_push"] = bool(record.get("gate_passed")) and outcome == "pr_opened"
    else:
        checks["gate_passed"] = True
        checks["pr_green_first_push"] = True

    good = passes_hard_gates(checks)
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
        "cache_hit_rate": hit,
        "actual_cost_usd": actual,
        "predicted_cost_usd": predicted,
        "issue_spend_to_date_usd": spend,
        "duration_s": duration_s,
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


def in_run_repair_attempts(record: dict[str, Any]) -> int:
    return max(_int(record.get("verify_repair_attempts")), _int(record.get("spec_repair_attempts")))


def is_mergeable_pr_run(record: dict[str, Any]) -> bool:
    """Merge-ready or merged: green required checks, PR outcome, ≤1 in-run repair."""
    if str(record.get("work_type") or "") == "spec":
        return False
    if record.get("outcome") not in PR_OUTCOMES:
        return False
    if not record.get("gate_passed"):
        return False
    if in_run_repair_attempts(record) > 1:
        return False
    return True


def build_line_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if str(r.get("work_type") or "") != "spec"]


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def _record_truthy(value: Any) -> bool:
    if value is True:
        return True
    if isinstance(value, str) and value.lower() in {"true", "yes", "1"}:
        return True
    return False


def _pr_reverted(
    record: dict[str, Any],
    *,
    repo_root: Path | None,
    revert_cache: dict[int, bool],
) -> bool:
    if record.get("pr_reverted") is True:
        return True
    if record.get("pr_reverted") is False:
        return False
    pr = record.get("pr")
    if not isinstance(pr, int) or pr <= 0 or repo_root is None:
        return False
    if pr not in revert_cache:
        revert_cache[pr] = pr_reverted_in_git(repo_root, pr)
    return revert_cache[pr]


def pr_reverted_in_git(repo_root: Path, pr_number: int) -> bool:
    """Approximate revert detection: oneline subjects matching Revert … #N."""
    if not repo_root.is_dir():
        return False
    try:
        proc = subprocess.run(
            ["git", "log", "--oneline", "--regexp-ignore-case", "--extended-regexp", "--all"],
            cwd=repo_root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    if proc.returncode != 0:
        return False
    needle = str(pr_number)
    for line in proc.stdout.splitlines():
        match = REVERT_PR_RE.search(line)
        if match and match.group(1) == needle:
            return True
    return False


def merged_issue_spend(records: list[dict[str, Any]]) -> list[float]:
    """Total spend per merged issue (latest issue_spend_to_date_usd when present)."""
    by_issue: dict[int, tuple[str, float]] = {}
    for record in records:
        if not _record_truthy(record.get("pr_merged")):
            continue
        issue = _int(record.get("issue"))
        if issue <= 0:
            continue
        ended = str(record.get("ended_at") or "")
        spend = _float(record.get("issue_spend_to_date_usd"))
        if spend <= 0:
            spend = _float(record.get("actual_cost_usd"))
        prev = by_issue.get(issue)
        if prev is None or ended >= prev[0]:
            by_issue[issue] = (ended, spend)
    return [pair[1] for pair in by_issue.values()]


def stay_merged_rate(
    records: list[dict[str, Any]],
    *,
    as_of: datetime,
    repo_root: Path | None,
) -> tuple[int, int, float | None]:
    """Merged PRs at least STAY_MERGED_DAYS before as_of that were not reverted."""
    cutoff = as_of - timedelta(days=STAY_MERGED_DAYS)
    revert_cache: dict[int, bool] = {}
    cohort = 0
    stayed = 0
    for record in records:
        if not _record_truthy(record.get("pr_merged")):
            continue
        merged_at = parse_iso(record.get("pr_merged_at"))
        if merged_at is None:
            merged_at = parse_iso(record.get("ended_at"))
        if merged_at is None or merged_at > cutoff:
            continue
        cohort += 1
        if not _pr_reverted(record, repo_root=repo_root, revert_cache=revert_cache):
            stayed += 1
    rate = (stayed / cohort) if cohort else None
    return cohort, stayed, rate


def legacy_streak_fields(scored: list[dict[str, Any]], target: int) -> dict[str, Any]:
    streak = 0
    for item in reversed(scored):
        if item.get("good"):
            streak += 1
        else:
            break
    good_n = sum(1 for item in scored if item.get("good"))
    return {
        "good": good_n,
        "good_rate": (good_n / len(scored)) if scored else None,
        "current_streak": streak,
        "streak_target": target,
        "streak_met": streak >= target,
    }


def production_line_report(
    records: list[dict[str, Any]],
    *,
    streak_target: int = STREAK_TARGET,
    repo_root: Path | None = None,
    as_of: datetime | None = None,
    rolling_window: int = ROLLING_BUILD_WINDOW,
) -> dict[str, Any]:
    scored = [score_record(r) for r in records]
    build_rows = build_line_records(records)
    window = build_rows[-rolling_window:] if rolling_window > 0 else build_rows
    mergeable = sum(1 for r in window if is_mergeable_pr_run(r))
    window_n = len(window)
    mergeable_rate = (mergeable / window_n) if window_n else None

    merged_costs = merged_issue_spend(records)
    median_merged = _median(merged_costs)
    as_of_dt = as_of or datetime.now(timezone.utc)
    stay_cohort, stay_ok, stay_rate = stay_merged_rate(records, as_of=as_of_dt, repo_root=repo_root)

    report: dict[str, Any] = {
        "runs_scored": len(scored),
        "rolling_window": rolling_window,
        "rolling_build_runs": window_n,
        "mergeable_pr_count": mergeable,
        "mergeable_pr_rate": mergeable_rate,
        "mergeable_pr_target": MERGEABLE_PR_RATE_TARGET,
        "mergeable_pr_target_met": mergeable_rate is not None and mergeable_rate >= MERGEABLE_PR_RATE_TARGET,
        "median_cost_merged_issue_usd": round(median_merged, 6) if median_merged is not None else None,
        "merged_issue_count": len(merged_costs),
        "median_cost_target_usd": MEDIAN_MERGED_COST_TARGET_USD,
        "median_cost_target_met": median_merged is not None and median_merged <= MEDIAN_MERGED_COST_TARGET_USD,
        "stay_merged_window_days": STAY_MERGED_DAYS,
        "stay_merged_cohort_count": stay_cohort,
        "stay_merged_count": stay_ok,
        "stay_merged_rate": stay_rate,
        "stay_merged_target": STAY_MERGED_RATE_TARGET,
        "stay_merged_target_met": stay_rate is not None and stay_rate >= STAY_MERGED_RATE_TARGET,
        "revert_detection": "git_log_oneline_revert_pr_reference",
        "latest": scored[-1] if scored else None,
    }
    report.update(legacy_streak_fields(scored, streak_target))
    return report


def _check_lines(checks: dict[str, bool]) -> list[str]:
    gates = [f"{n}: {'pass' if v else 'fail'}" for n, v in sorted(checks.items()) if n in HARD_GATES]
    diag = [f"{n}: {'ok' if v else 'low'}" for n, v in sorted(checks.items()) if n not in HARD_GATES]
    lines: list[str] = []
    if gates:
        lines.extend(["### Gates", "", *(f"- {row}" for row in gates), ""])
    if diag:
        lines.extend(["### Diagnostics", "", *(f"- {row}" for row in diag), ""])
    return lines


def markdown_session(score: dict[str, Any]) -> str:
    checks = score.get("checks") or {}
    rate = score.get("cache_hit_rate")
    rate_s = f"{rate:.2f}" if isinstance(rate, float) else "n/a"
    lines = [
        "## Run quality (session)",
        "",
        f"- Role: {score.get('role')} | sessions: {score.get('sessions', 1)} | "
        f"clean: {'yes' if score.get('session_good') else 'no'}",
        f"- Steps {score.get('steps', 'n/a')}/{score.get('step_cap', 'n/a')} | "
        f"tools {score.get('tool_calls', 'n/a')} | {score.get('duration_s', 'n/a')}s",
        f"- Tokens in/cached/out: {score.get('tokens_in', 'n/a')}/"
        f"{score.get('tokens_cached', 'n/a')}/{score.get('tokens_out', 'n/a')} | cache {rate_s}",
        "",
    ]
    breakdown = score.get("session_breakdown")
    if isinstance(breakdown, list) and len(breakdown) > 1:
        lines.append("### Sessions")
        for row in breakdown:
            if not isinstance(row, dict):
                continue
            lines.append(
                f"- {row.get('label', 'session')}: tools {row.get('tool_calls', 'n/a')}, "
                f"out {row.get('tokens_out', 'n/a')}"
            )
        lines.append("")
    lines.extend(_check_lines(checks))
    if score.get("notes"):
        lines.extend(["", str(score["notes"])])
    return "\n".join(lines).rstrip() + "\n"


def markdown_record(score: dict[str, Any]) -> str:
    checks = score.get("checks") or {}
    lines = [
        "## Run quality (record)",
        "",
        f"- {score.get('run_id')} | {score.get('role')} | outcome {score.get('outcome')} | "
        f"clean: {'yes' if score.get('good') else 'no'}",
        f"- Cost ${score.get('actual_cost_usd')} | tokens "
        f"{score.get('tokens_in')}/{score.get('tokens_cached')}/{score.get('tokens_out')}",
        "",
    ]
    lines.extend(_check_lines(checks))
    return "\n".join(lines).rstrip() + "\n"


def _pct(rate: Any) -> str:
    return f"{rate:.0%}" if isinstance(rate, (float, int)) else "n/a"


def markdown_production_line(report: dict[str, Any]) -> str:
    mergeable_rate = report.get("mergeable_pr_rate")
    median_cost = report.get("median_cost_merged_issue_usd")
    median_s = f"${median_cost:.4f}" if isinstance(median_cost, (float, int)) else "n/a"
    stay_rate = report.get("stay_merged_rate")
    lines = [
        "## Production line (run records)",
        "",
        f"- Rolling {report.get('rolling_window')} build runs: {report.get('rolling_build_runs')}",
        f"- Mergeable PR rate: {_pct(mergeable_rate)} "
        f"({report.get('mergeable_pr_count')} mergeable; target ≥ {_pct(report.get('mergeable_pr_target'))})",
        f"- Median cost per merged issue: {median_s} "
        f"({report.get('merged_issue_count')} issues; target ≤ ${report.get('median_cost_target_usd')})",
        f"- {report.get('stay_merged_window_days')}-day stay-merged rate: {_pct(stay_rate)} "
        f"({report.get('stay_merged_count')}/{report.get('stay_merged_cohort_count')} in cohort; "
        f"target ≥ {_pct(report.get('stay_merged_target'))})",
        f"- Revert detection: {report.get('revert_detection')}",
        "",
    ]
    return "\n".join(lines)


def write_outputs(payload: dict[str, Any], markdown: str, out_md: Path | None, out_json: Path | None) -> None:
    if out_json:
        out_json.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if out_md:
        out_md.write_text(markdown, encoding="utf-8")
    sys.stdout.write(markdown)


def default_session_dir(explicit: Path | None) -> Path | None:
    if explicit is not None:
        return explicit
    record = os.environ.get("OC_RECORD_DIR")
    if record:
        return Path(record) / "usage"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session-dir", type=Path)
    parser.add_argument("--session", type=Path)
    parser.add_argument("--record", type=Path)
    parser.add_argument("--record-dir", type=Path)
    parser.add_argument("--runs-dir", type=Path)
    parser.add_argument("--spec", type=Path)
    parser.add_argument("--patch", type=Path)
    parser.add_argument("--role", choices=sorted(ROLE_AGENTS))
    parser.add_argument("--opencode-json", type=Path, default=DEFAULT_OPENCODE_JSON)
    parser.add_argument(
        "--streak",
        type=int,
        default=STREAK_TARGET,
        help="Legacy streak_target field in production_line JSON only",
    )
    parser.add_argument("--rolling-window", type=int, default=ROLLING_BUILD_WINDOW)
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Git repo root for revert detection on stay-merged rate",
    )
    parser.add_argument(
        "--as-of",
        type=str,
        default=None,
        help="UTC ISO timestamp for stay-merged cohort cutoff (default: now)",
    )
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    caps = step_caps(args.opencode_json)
    payload: dict[str, Any] = {}
    markdown = ""
    duration_s = duration_from_clock(args.record_dir)
    issue_hint = os.environ.get("OC_ISSUE_NUMBER", "")
    surgical, extra = surgical_diff(args.spec, args.patch, issue_hint)
    session_dir = args.session_dir
    if session_dir is None and not args.session and not args.record and not args.runs_dir:
        session_dir = default_session_dir(None)

    if args.session or session_dir is not None:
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
            session_score = score_session(
                data,
                role,
                caps,
                duration_s=duration_s,
                surgical=surgical,
            )
            session_score["sessions"] = 1
        else:
            session_score = score_sessions(
                session_dir,
                role,
                caps,
                duration_s=duration_s,
                surgical=surgical,
            )
        if extra:
            session_score["extra_paths"] = extra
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
        record_score = score_record(record, args.role, surgical=surgical)
        payload["record"] = record_score
        markdown += markdown_record(record_score)

    if args.runs_dir:
        as_of = parse_iso(args.as_of) if args.as_of else None
        report = production_line_report(
            load_records(args.runs_dir),
            streak_target=args.streak,
            repo_root=args.repo_root,
            as_of=as_of,
            rolling_window=args.rolling_window,
        )
        payload["production_line"] = report
        markdown += markdown_production_line(report)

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
