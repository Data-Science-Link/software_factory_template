# opencode-capture-usage tests

`scripts/test-opencode-capture-usage.sh` exercises `scripts/opencode-capture-usage.sh` using sanitized session export JSON from `tests/factory-usage/` (via `OPENCODE_USAGE_FIXTURE`).

Legacy `opencode stats --models` text fixtures were removed in favor of export-derived totals (#396).