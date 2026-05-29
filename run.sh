#!/usr/bin/env bash
set -euo pipefail

# Startup script for the CMDB-Splunk Coverage daemon
# Adjust CONFIG_PATH as needed.

CONFIG_PATH="${CONFIG_PATH:-/etc/cmdb-splunk-coverage/config.yaml}"

exec uv run python -m src.cmdb_splunk_coverage.main --config "$CONFIG_PATH"
