#!/usr/bin/env bash
# Compatibility shim (#412): reusable-pr-check still calls this name until workflows sync.
set -euo pipefail
exec bash "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/test-route-model.sh" "$@"