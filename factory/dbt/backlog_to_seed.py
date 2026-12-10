#!/usr/bin/env python3
"""Write the planned_work dbt seed from site-data/backlog.json.

The seed is generated at build time and is not a committed source of truth.
A missing backlog file writes a header-only CSV so dbt still compiles.
Spec-comment scraping is intentionally not done here: estimates then come
from history or the per-issue target, and the basis column says which.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

COLUMNS = (
    "issue",
    "title",
    "priority",
    "risk",
    "status",
    "is_selected",
    "predicted_cost_usd",
    "predicted_basis",
)


def _selected(item):
    if item.get("selected") is True:
        return True
    return item.get("status") == "factory:selected"


def rows_from_backlog(items):
    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("status") == "epic":
            continue
        number = item.get("number", item.get("issue"))
        if number is None:
            continue
        rows.append(
            {
                "issue": number,
                "title": item.get("title") or "",
                "priority": item.get("priority") or "none",
                "risk": item.get("risk") or "unlabeled",
                "status": item.get("status") or "open",
                "is_selected": "true" if _selected(item) else "false",
                "predicted_cost_usd": "",
                "predicted_basis": "",
            }
        )
    rows.sort(key=lambda row: int(row["issue"]))
    return rows


def write_seed(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_backlog(path: Path):
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        sys.stderr.write("ERROR: cannot read backlog {}: {}\n".format(path, exc))
        return []
    if not isinstance(data, list):
        sys.stderr.write("ERROR: backlog {} must be a JSON array\n".format(path))
        return []
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backlog", default="site-data/backlog.json")
    parser.add_argument("--out", default="factory/dbt/seeds")
    args = parser.parse_args(argv)
    rows = rows_from_backlog(load_backlog(Path(args.backlog)))
    dest = Path(args.out) / "planned_work.csv"
    write_seed(dest, rows)
    print("Wrote {} planned_work row(s) -> {}".format(len(rows), dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
