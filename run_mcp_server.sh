#!/usr/bin/env bash
# Launcher script for the Lead Intelligence MCP server.
#
# Claude Desktop invokes this script (via claude_desktop_config.json). The
# script cd's into the project root and starts the server with python -m so
# that package imports (src.*, mcp_server.*) resolve correctly.
#
# Absolute paths are used throughout because Claude Desktop spawns the
# process with an unpredictable CWD.

set -euo pipefail

PROJECT_ROOT="/Users/donghyeonna/Lead analysis"
PYTHON_BIN="/Library/Frameworks/Python.framework/Versions/3.12/bin/python3"

cd "$PROJECT_ROOT"
export PYTHONPATH="$PROJECT_ROOT"

exec "$PYTHON_BIN" -m mcp_server.server
