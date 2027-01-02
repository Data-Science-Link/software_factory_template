#!/usr/bin/env python3
"""Pick the DeepInfra worker model from a spec and optional issue labels.

Reads only the spec file and .factory/models.yaml (or --models). No network and no
cost prediction — spend caps use recorded actuals (see scripts/factory-run-start.py).

Default model: models.yaml ``default_model``. Fallback: ``fallback_model`` when the issue
has the ``model:strong`` GitHub label. A spec's ``model`` is kept only with a non-empty
``model_override_reason`` (owner override). Adopter labels such as ``complexity:*`` and
``work_type:*`` are ignored for routing.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from factory_spec_front_matter import split_front_matter as _split_spec_front_matter  # noqa: E402

ROOT = HERE.parent
DEFAULT_MODELS = ROOT / ".factory" / "models.yaml"
SPEC_MARKER = "<!-- factory-spec v1 -->"
STRONG_LABEL = "model:strong"

OWNED_WRITE_FIELDS = ("model", "model_reason", "price_table_version", "budget_cap_usd")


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
        raise SystemExit(f"invalid spec front matter YAML: {fm['__yaml_error__']}")
    if fm is None:
        return None, body
    return fm, body


def is_empty_model(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _legacy_default_fallback(data: dict[str, Any]) -> tuple[str, str]:
    """Adopter catalogs that still ship routing_rules (pinned @v0 starters)."""
    rules = data.get("routing_rules") or []
    default: str | None = None
    fallback: str | None = None
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        when = rule.get("when") or {}
        mid = rule.get("model")
        if not isinstance(mid, str) or not mid.strip():
            continue
        if when == {}:
            default = mid.strip()
        if rule.get("rule") == 1:
            fallback = mid.strip()
    if default and fallback:
        return default, fallback
    raise SystemExit(
        "models.yaml must define default_model and fallback_model "
        "(or legacy routing_rules with a default rule and rule 1)"
    )


def default_and_fallback(data: dict[str, Any]) -> tuple[str, str]:
    d = data.get("default_model")
    f = data.get("fallback_model")
    if isinstance(d, str) and d.strip() and isinstance(f, str) and f.strip():
        return d.strip(), f.strip()
    return _legacy_default_fallback(data)


def label_requests_strong(labels: list[str]) -> bool:
    return any(ln.strip().lower() == STRONG_LABEL for ln in labels)


def route_model(
    fm: dict[str, Any],
    *,
    labels: list[str] | None,
    data: dict[str, Any],
) -> dict[str, Any]:
    default_id, fallback_id = default_and_fallback(data)
    budget = data.get("budget") or {}
    price_table_version = data.get("price_table_version", "")

    spec_model = fm.get("model")
    override_reason = fm.get("model_override_reason")
    is_override = (
        not is_empty_model(spec_model)
        and isinstance(override_reason, str)
        and bool(override_reason.strip())
    )

    if is_override:
        model_id = str(spec_model).strip()
        return {
            "model": model_id,
            "model_reason": f"owner override: {override_reason.strip()}",
            "route": "override",
            "routed_rule": "override",
            "model_override": True,
            "budget_cap_usd": float(budget.get("issue_cap_usd", 1.0)),
            "issue_target_usd": float(budget.get("issue_target_usd", 0.15)),
            "price_table_version": price_table_version,
        }

    if label_requests_strong(labels or []):
        return {
            "model": fallback_id,
            "model_reason": f"issue label {STRONG_LABEL} → fallback_model",
            "route": "strong",
            "routed_rule": "strong",
            "model_override": False,
            "budget_cap_usd": float(budget.get("issue_cap_usd", 1.0)),
            "issue_target_usd": float(budget.get("issue_target_usd", 0.15)),
            "price_table_version": price_table_version,
        }

    return {
        "model": default_id,
        "model_reason": "default_model",
        "route": "default",
        "routed_rule": "default",
        "model_override": False,
        "budget_cap_usd": float(budget.get("issue_cap_usd", 1.0)),
        "issue_target_usd": float(budget.get("issue_target_usd", 0.15)),
        "price_table_version": price_table_version,
    }


def read_labels(path: Path | None) -> list[str]:
    if path is None or not path.is_file():
        return []
    return [
        ln.strip()
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines()
        if ln.strip()
    ]


# --write line patch (owned fields only; same style as the old predict script)
_NEEDS_QUOTES = re.compile(
    r"^(?:"
    r"null|true|false|yes|no|on|off|~|"
    r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?"
    r")$",
    re.I,
)


def _line_core(line: str) -> str:
    return line.lstrip("\ufeff").rstrip("\r\n")


def _line_ending(line: str) -> str:
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return "\n"


def _is_field_line(line: str, key: str) -> bool:
    return bool(re.match(rf"^{re.escape(key)}:(\s|$)", _line_core(line)))


def _is_continuation(line: str) -> bool:
    core = line.rstrip("\r\n")
    return bool(core) and core[0] in " \t"


def _quote_if_needed(text: str) -> str:
    if text == "":
        return ""
    needs = (
        text[0] in " \t'\"&*!%@`|>{}[]?,:"
        or text[-1] in " \t"
        or (text[0] == "-" and (len(text) == 1 or text[1] in " \t"))
        or "#" in text
        or ": " in text
        or text.endswith(":")
        or "\n" in text
        or bool(_NEEDS_QUOTES.fullmatch(text))
    )
    if needs:
        return "'" + text.replace("'", "''") + "'"
    return text


def format_owned_value(key: str, value: Any) -> str:
    if key == "budget_cap_usd":
        return f"{float(value):.2f}"
    return _quote_if_needed(str(value))


def _front_matter_bounds(lines: list[str]) -> tuple[int, int]:
    search_from = 0
    for i, line in enumerate(lines):
        if SPEC_MARKER in line:
            search_from = i + 1
            break
    start = None
    for i in range(search_from, len(lines)):
        if _line_core(lines[i]).strip() == "---":
            if start is None:
                start = i
            else:
                return start, i
    raise SystemExit("cannot --write: missing YAML front matter delimiters")


def patch_owned_fields(text: str, updates: dict[str, Any]) -> str:
    updates = {k: updates[k] for k in OWNED_WRITE_FIELDS if k in updates}
    lines = text.splitlines(keepends=True)
    if not lines:
        raise SystemExit("cannot --write: empty file")
    start, end = _front_matter_bounds(lines)
    seen: set[str] = set()
    out: list[str] = []
    out.extend(lines[: start + 1])
    i = start + 1
    while i < end:
        line = lines[i]
        matched: str | None = None
        for key in updates:
            if _is_field_line(line, key):
                matched = key
                break
        if matched is None:
            out.append(line)
            i += 1
            continue
        j = i + 1
        while j < end and _is_continuation(lines[j]):
            j += 1
        if matched in seen:
            i = j
            continue
        seen.add(matched)
        nl = _line_ending(line)
        out.append(f"{matched}: {format_owned_value(matched, updates[matched])}{nl}")
        i = j
    missing = [k for k in OWNED_WRITE_FIELDS if k in updates and k not in seen]
    if missing:
        nl = _line_ending(lines[end]) if end < len(lines) else "\n"
        for key in missing:
            out.append(f"{key}: {format_owned_value(key, updates[key])}{nl}")
    out.extend(lines[end:])
    return "".join(out)


def compute(
    spec_path: Path,
    models_path: Path,
    *,
    labels_path: Path | None,
    write: bool,
    as_json: bool,
) -> dict[str, Any]:
    raw = spec_path.read_text(encoding="utf-8")
    _prefix, rest = split_marker(raw)
    fm, _body = split_front_matter(rest)
    if fm is None:
        raise SystemExit(f"{spec_path}: missing YAML front matter")

    data = yaml.safe_load(models_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"{models_path}: root must be a mapping")

    labels = read_labels(labels_path)
    result = route_model(fm, labels=labels, data=data)
    result["spec_path"] = str(spec_path)
    result["models_path"] = str(models_path)
    result["complexity"] = fm.get("complexity")
    result["risk"] = fm.get("risk")
    result["work_type"] = fm.get("work_type")

    if write:
        spec_path.write_text(
            patch_owned_fields(
                raw,
                {
                    "model": result["model"],
                    "model_reason": result["model_reason"],
                    "budget_cap_usd": result["budget_cap_usd"],
                    "price_table_version": result["price_table_version"],
                },
            ),
            encoding="utf-8",
        )

    if as_json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"model: {result['model']}")
        print(f"model_reason: {result['model_reason']}")
        print(f"route: {result['route']}")
        print(f"routed_rule: {result['routed_rule']}")

    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path, help="Spec markdown file")
    parser.add_argument(
        "--models",
        type=Path,
        default=DEFAULT_MODELS,
        help="Path to models.yaml",
    )
    parser.add_argument(
        "--labels",
        type=Path,
        default=None,
        help="issue-labels.txt (one GitHub label per line)",
    )
    parser.add_argument("--write", action="store_true", help="Patch owned front-matter fields")
    parser.add_argument("--json", action="store_true", help="JSON on stdout")
    args = parser.parse_args()

    if not args.spec.is_file():
        raise SystemExit(f"spec not found: {args.spec}")
    if not args.models.is_file():
        raise SystemExit(f"models file not found: {args.models}")

    compute(
        args.spec,
        args.models,
        labels_path=args.labels,
        write=args.write,
        as_json=args.json,
    )


if __name__ == "__main__":
    main()