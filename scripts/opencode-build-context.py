#!/usr/bin/env python3
"""Shim: issue context loader; implementation in factory-context.py."""
import importlib.util
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "factory_context", Path(__file__).resolve().parent / "factory-context.py"
)
_mod = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(_mod)
sys.exit(_mod.dispatch_entry("issue"))