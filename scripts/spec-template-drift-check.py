#!/usr/bin/env python3
"""Check that .factory/templates/spec.md matches the 5-section contract."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TEMPLATE = Path(".factory/templates/spec.md")
FIVE_SECTIONS = (
    "Goal",
    "Files",
    "Acceptance Criteria",
    "Verification",
    "Out of Scope",
)


def extract_headings(markdown: str) -> list[str]:
    return [
        m.group(1).strip()
        for line in markdown.splitlines()
        if (m := re.match(r"^##\s+(.+?)\s*$", line))
    ]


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

    print("template sections OK: " + ", ".join(FIVE_SECTIONS))
    return 0


if __name__ == "__main__":
    sys.exit(main())