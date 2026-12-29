#!/usr/bin/env python3
"""Classify a failed agent run for routing the next run (issue #92, models.yaml rule 5).

Reads the run's opencode.log after the worker has exited and prints one line,
`error_class=tool_or_reasoning_format`, `error_class=repetition_loop`, or `error_class=other`,
also appended to $GITHUB_OUTPUT (or --github-output). The class is carried into the #84
failure marker, and scripts/factory-run-start.py reads it on the next run: DeepSeek +
tool_or_reasoning_format routes to Qwen3-Coder (rule 5).

When sanitized OpenCode session exports (`session-*.json`) are present, they are the
primary signal for `repetition_loop`: `--format default` logs never contain `finish=length`
or token counts. Pass `--session-dir`, or leave it unset to use `$OC_RECORD_DIR/usage`,
or a `usage/` sibling of `--log`.

Deterministic and offline. The log holds model text too, so a worker could print these
strings itself; the only effect is that the NEXT owner-triggered run uses another model listed
in models.yaml, still under the issue cap.

When ``agent-failure-reason.txt`` sits next to the log (written by opencode-agent-run.sh when
the worker refuses before OpenCode starts, issue #150, or when a stuck turn hits the output
limit with zero edits), its value wins over log heuristics.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

# OpenCode / AI SDK tool-call and reasoning-format failures (#88: SchemaError on `read`).
PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"SchemaError",
        r"AI_InvalidToolArgumentsError",
        r"AI_NoSuchToolError",
        r"AI_ToolCallRepairError",
        r"InvalidToolInputError",
        r"invalid tool call",
        r"unavailable tool",
        r"tool call validation failed",
        r"reasoning_content",
    )
]
# One stray line is noise; a model that keeps failing its tool calls is the signal.
THRESHOLD = 3
MAX_BYTES = 5_000_000

# Per-turn cap in opencode.json is 8192; the live loop hit 32k. Treat either as "high".
HIGH_OUTPUT_TOKENS = 8000
EDIT_TOOLS = frozenset({"edit", "write", "apply_patch"})
LENGTH_RE = re.compile(
    r"finish(?:_reason)?\s*[=:]\s*length|\"finish(?:_reason)?\"\s*:\s*\"length\"|"
    r"finish=length|reason:\s*[\"']?length",
    re.IGNORECASE,
)
OUTPUT_TOKEN_RE = re.compile(
    r"(?:output(?:\s+tokens)?|tokens_out|completion_tokens)\s*[=:]\s*"
    r"([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kKmM])?",
    re.IGNORECASE,
)
EDIT_TOOL_RE = re.compile(
    r"\b(?:tool(?:_call)?|called)\b.*\b(?:edit|write|apply_patch)\b|"
    r"\b(?:edit|write|apply_patch)\b.*\b(?:tool|filePath|path)\b",
    re.IGNORECASE,
)
NO_EDIT_RE = re.compile(
    r"no changes produced|zero file edits|0 edits|no edits",
    re.IGNORECASE,
)


AGENT_REASON = "agent-failure-reason.txt"
KNOWN_AGENT_REASONS = frozenset({"empty_instruction", "repetition_loop", "verification_failed"})


def classify(text: str, session_dir: Path | None = None) -> str:
    hits = sum(1 for line in text.splitlines() if any(p.search(line) for p in PATTERNS))
    if hits >= THRESHOLD:
        return "tool_or_reasoning_format"
    session_state = inspect_sessions(session_dir)
    if session_state is not None:
        return "repetition_loop" if session_state else "other"
    if repetition_loop(text):
        return "repetition_loop"
    return "other"


def _parse_token_count(raw: str, suffix: str | None) -> int:
    try:
        value = float(raw.replace(",", ""))
    except ValueError:
        return 0
    if suffix:
        unit = suffix.lower()
        if unit == "k":
            value *= 1000
        elif unit == "m":
            value *= 1_000_000
    return int(value)


def _output_tokens(text: str) -> int:
    best = 0
    for match in OUTPUT_TOKEN_RE.finditer(text):
        best = max(best, _parse_token_count(match.group(1), match.group(2)))
    return best


def repetition_loop(text: str) -> bool:
    """True when a turn hit the output/length cap and the log shows no file edits."""
    length_hit = bool(LENGTH_RE.search(text))
    high_out = _output_tokens(text) >= HIGH_OUTPUT_TOKENS
    if not (length_hit or high_out):
        return False
    if EDIT_TOOL_RE.search(text):
        return False
    if NO_EDIT_RE.search(text):
        return True
    # Length/high-output with no edit-tool evidence is the live repetition-loop shape.
    return True


def resolve_session_dir(log: Path, explicit: Path | None) -> Path | None:
    if explicit is not None:
        return explicit
    record = os.environ.get("OC_RECORD_DIR")
    if record:
        candidate = Path(record) / "usage"
        if candidate.is_dir():
            return candidate
    return log.parent / "usage"


def _as_int(value: object) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str):
        return _parse_token_count(value, None)
    return 0


def _tokens_output(obj: object) -> int:
    if not isinstance(obj, dict):
        return 0
    tokens = obj.get("tokens")
    if isinstance(tokens, dict):
        return _as_int(tokens.get("output"))
    return 0


def _load_session(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def inspect_sessions(session_dir: Path | None) -> bool | None:
    """None if no parseable session export; else whether the run is a repetition loop."""
    if session_dir is None or not session_dir.is_dir():
        return None
    saw_session = False
    length_or_high = False
    saw_edit = False
    for path in sorted(session_dir.glob("session-*.json")):
        data = _load_session(path)
        if data is None:
            continue
        saw_session = True
        if _tokens_output(data.get("info")) >= HIGH_OUTPUT_TOKENS:
            length_or_high = True
        messages = data.get("messages")
        if not isinstance(messages, list):
            continue
        for message in messages:
            if not isinstance(message, dict):
                continue
            info = message.get("info") if isinstance(message.get("info"), dict) else {}
            role = str(info.get("role") or "")
            if role == "assistant" and str(info.get("finish") or "") == "length":
                length_or_high = True
            if role == "assistant" and _tokens_output(info) >= HIGH_OUTPUT_TOKENS:
                length_or_high = True
            parts = message.get("parts")
            if not isinstance(parts, list):
                continue
            for part in parts:
                if not isinstance(part, dict):
                    continue
                kind = str(part.get("type") or "")
                if kind == "tool" and str(part.get("tool") or "") in EDIT_TOOLS:
                    saw_edit = True
                if kind == "step-finish":
                    if str(part.get("reason") or "") == "length":
                        length_or_high = True
                    if _tokens_output(part) >= HIGH_OUTPUT_TOKENS:
                        length_or_high = True
    if not saw_session:
        return None
    return bool(length_or_high and not saw_edit)


def session_repetition_loop(session_dir: Path | None) -> bool:
    """True when session exports show a length/high-output turn and no edit tools."""
    return inspect_sessions(session_dir) is True


def agent_reason(log: Path) -> str | None:
    reason = log.parent / AGENT_REASON
    try:
        code = reason.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return code if code in KNOWN_AGENT_REASONS else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--session-dir", type=Path, default=None)
    ap.add_argument("--github-output", type=Path, default=None)
    a = ap.parse_args()
    text = ""
    try:
        with open(a.log, "rb") as fh:
            text = fh.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        text = ""
    pre = agent_reason(a.log)
    klass = pre if pre is not None else classify(text, resolve_session_dir(a.log, a.session_dir))
    line = f"error_class={klass}"
    print(line)
    out = a.github_output or (Path(os.environ["GITHUB_OUTPUT"]) if os.environ.get("GITHUB_OUTPUT") else None)
    if out is not None:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
