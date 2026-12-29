#!/usr/bin/env python3
"""Helpers for OpenCode `opencode run --format json` NDJSON output (session continue, spec extract)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{4,120}$")


def iter_events(path: Path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            yield obj


def pick_session_id(events) -> str | None:
    found: str | None = None
    for ev in events:
        for key in ("sessionID", "sessionId", "session_id"):
            val = ev.get(key)
            if isinstance(val, str) and SESSION_ID_RE.fullmatch(val):
                found = val
        sid = ev.get("session")
        if isinstance(sid, dict):
            val = sid.get("id")
            if isinstance(val, str) and SESSION_ID_RE.fullmatch(val):
                found = val
        if ev.get("type") in {"session", "session.created", "session.start"}:
            val = ev.get("id")
            if isinstance(val, str) and SESSION_ID_RE.fullmatch(val):
                found = val
    return found


def assistant_text_chunks(events) -> list[str]:
    chunks: list[str] = []
    for ev in events:
        if ev.get("type") == "text" and isinstance(ev.get("text"), str):
            chunks.append(ev["text"])
            continue
        part = ev.get("part")
        if isinstance(part, dict) and part.get("type") == "text":
            t = part.get("text")
            if isinstance(t, str):
                chunks.append(t)
        message = ev.get("message")
        if not isinstance(message, dict):
            continue
        parts = message.get("parts")
        if not isinstance(parts, list):
            continue
        info = message.get("info") if isinstance(message.get("info"), dict) else {}
        if str(info.get("role") or "") != "assistant":
            continue
        for p in parts:
            if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str):
                chunks.append(p["text"])
    return chunks


def cmd_session_id(path: Path) -> int:
    events = list(iter_events(path))
    sid = pick_session_id(events)
    if sid:
        sys.stdout.write(sid + "\n")
        return 0
    return 1


def cmd_append_log(jsonl: Path, log: Path) -> int:
    events = list(iter_events(jsonl))
    chunks = assistant_text_chunks(events)
    if not chunks:
        return 0
    blob = "\n".join(chunks).strip()
    if not blob:
        return 0
    existing = ""
    if log.is_file():
        existing = log.read_text(encoding="utf-8", errors="replace")
    if blob in existing:
        return 0
    with log.open("a", encoding="utf-8") as fh:
        if existing and not existing.endswith("\n"):
            fh.write("\n")
        fh.write(blob)
        if not blob.endswith("\n"):
            fh.write("\n")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_sid = sub.add_parser("session-id", help="print session id from NDJSON")
    p_sid.add_argument("jsonl", type=Path)
    p_app = sub.add_parser("append-log", help="append assistant text from NDJSON to a log file")
    p_app.add_argument("jsonl", type=Path)
    p_app.add_argument("log", type=Path)
    args = ap.parse_args()
    if args.cmd == "session-id":
        return cmd_session_id(args.jsonl)
    return cmd_append_log(args.jsonl, args.log)


if __name__ == "__main__":
    sys.exit(main())