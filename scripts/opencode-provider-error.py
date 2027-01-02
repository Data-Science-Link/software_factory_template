#!/usr/bin/env python3
"""Classify DeepInfra/OpenCode provider overload and rate-limit errors in spec-run logs.

Used by opencode-spec-run.sh (retry/backoff) and opencode-spec-draft.py (do not treat as lint).
"""
from __future__ import annotations

import re
import sys

# HTTP / API patterns (case-insensitive scan over the log).
_PROVIDER_PATTERNS = (
    re.compile(r"\b429\b"),
    re.compile(r"engine_overloaded", re.I),
    re.compile(r"model busy,\s*retry later", re.I),
    re.compile(r"rate[- ]limit", re.I),
    re.compile(r"\boverloaded_error\b", re.I),
    re.compile(r"\b5\d{2}\b.*\b(error|unavailable|timeout)\b", re.I),
    re.compile(r"service unavailable", re.I),
    re.compile(r"bad gateway", re.I),
    re.compile(r"gateway timeout", re.I),
)

_RETRY_AFTER_HEADER = re.compile(
    r"retry[- ]after[:\s]+(\d+(?:\.\d+)?)",
    re.I,
)
_RETRY_AFTER_SEC = re.compile(
    r"retry[- ]after[:\s]+(\d+(?:\.\d+)?)\s*s(?:ec(?:onds?)?)?\b",
    re.I,
)

DEFAULT_BACKOFFS = (10, 30, 60)


def is_provider_error_text(text: str) -> bool:
    if not text:
        return False
    sample = text[-120_000:] if len(text) > 120_000 else text
    return any(p.search(sample) for p in _PROVIDER_PATTERNS)


def retry_after_seconds(text: str) -> int | None:
    if not text:
        return None
    for pat in (_RETRY_AFTER_SEC, _RETRY_AFTER_HEADER):
        m = pat.search(text)
        if m:
            try:
                return max(1, int(float(m.group(1))))
            except ValueError:
                pass
    return None


def backoff_schedule(attempt: int, log_text: str) -> int:
    """Seconds to sleep before retry attempt `attempt` (1-based, before 2nd try)."""
    ra = retry_after_seconds(log_text)
    if ra is not None:
        return min(ra, 300)
    idx = min(max(attempt - 1, 0), len(DEFAULT_BACKOFFS) - 1)
    return DEFAULT_BACKOFFS[idx]


def provider_error_problem(log_text: str, exit_code: int | None) -> str | None:
    if not is_provider_error_text(log_text):
        return None
    code = exit_code if exit_code is not None else "?"
    return (
        f"provider_error: DeepInfra/OpenCode returned overload or rate-limit (exit {code}). "
        "The harness retried with backoff; retry `/oc spec` later when the model is less busy."
    )


def main() -> int:
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_test = sub.add_parser("test-log", help="exit 0 when log looks like a provider error")
    p_test.add_argument("log")
    p_back = sub.add_parser("backoff", help="print seconds to sleep before next attempt")
    p_back.add_argument("attempt", type=int, help="1-based attempt that just failed")
    p_back.add_argument("log")
    args = ap.parse_args()
    if args.cmd == "test-log":
        text = open(args.log, encoding="utf-8", errors="replace").read()
        return 0 if is_provider_error_text(text) else 1
    if args.cmd == "backoff":
        text = open(args.log, encoding="utf-8", errors="replace").read()
        print(backoff_schedule(args.attempt, text))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())