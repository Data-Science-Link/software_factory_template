#!/usr/bin/env python3
"""Render the factory dashboard.

Usage:
    scripts/factory-site.py --out site --data site-data [--repo-root .]
        [--now <utc>] [--repo owner/name] [--data-mode live|sample]

Assets are read from scripts/factory-site-lib, next to this file, not from
--repo-root. Stdlib plus PyYAML only.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "factory-site-lib"))

from factory_site.build import main

if __name__ == "__main__":
    raise SystemExit(main())
