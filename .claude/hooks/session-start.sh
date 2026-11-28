#!/bin/bash
set -euo pipefail

# Only run in remote (Claude Code on the web) environments
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

# Install Python dependencies from requirements.txt
if [ -f "$CLAUDE_PROJECT_DIR/requirements.txt" ]; then
  pip install -q --force-reinstall --ignore-installed -r "$CLAUDE_PROJECT_DIR/requirements.txt" 2>/dev/null || \
  pip install -q -r "$CLAUDE_PROJECT_DIR/requirements.txt"
fi
