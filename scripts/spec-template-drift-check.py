#!/usr/bin/env python3
"""Check spec template contract and that models.yaml owns price_table_version (#393)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

TEMPLATE = Path(".factory/templates/spec.md")
MODELS = Path(".factory/models.yaml")
FIVE_SECTIONS = (
    "Goal",
    "Files",
    "Acceptance Criteria",
    "Verification",
    "Out of Scope",
)


def extract_headings(markdown: str) -> list[str]:
    import re

    return [
        m.group(1).strip()
        for line in markdown.splitlines()
        if (m := re.match(r"^##\s+(.+?)\s*$", line))
    ]


def models_price_table_version() -> str | None:
    if not MODELS.is_file():
        return None
    data = yaml.safe_load(MODELS.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    ptv = data.get("price_table_version")
    if ptv is None or str(ptv).strip() == "":
        return None
    return str(ptv)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=TEMPLATE, help="spec template to check")
    args = parser.parse_args()

    path = args.template
    if not path.is_file():
        print(f"drift: missing template {path}", file=sys.stderr)
        return 1

    text = path.read_text(encoding="utf-8")
    headings = extract_headings(text)
    if headings != list(FIVE_SECTIONS):
        print(
            "drift: template must have exactly these ## sections in order: "
            + ", ".join(FIVE_SECTIONS)
            + f" (got {headings!r})",
            file=sys.stderr,
        )
        return 1

    models_version = models_price_table_version()
    if models_version is None:
        print(
            "drift: price_table_version missing or empty in .factory/models.yaml",
            file=sys.stderr,
        )
        return 1

    # Body-only template: the harness fills price_table_version from models.yaml at draft time.
    print(f"template sections OK: {', '.join(FIVE_SECTIONS)}")
    print(
        f"price_table_version OK: {models_version} "
        "(body-only template; harness fills from models.yaml)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())