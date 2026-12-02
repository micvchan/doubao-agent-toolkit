#!/usr/bin/env bash
# Install the github-safe-fetch skill into a Doubao (or compatible) skill directory.
#
# Usage:
#   ./scripts/install.sh
#   ./scripts/install.sh ~/.doubao/agent_mode/workspace/.user_skills
set -euo pipefail

dest="${1:-$HOME/.doubao/agent_mode/workspace/.user_skills}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source_dir="$here/../skills/github-safe-fetch"

if [ ! -d "$source_dir" ]; then
  echo "skill folder not found: $source_dir" >&2
  exit 1
fi

mkdir -p "$dest"
# Merge rather than replace: keeps the install idempotent and never deletes
# anything the caller already had.
cp -R "$source_dir/." "$dest/github-safe-fetch/"

echo "installed: $dest/github-safe-fetch"

if command -v python3 >/dev/null 2>&1; then
  echo
  echo "environment check:"
  python3 "$dest/github-safe-fetch/scripts/gh_safe.py" doctor || true
else
  echo "warning: python3 not found; install Python 3.10+ then run the doctor command" >&2
fi

echo
echo "MCP server (works with any MCP client, not just Doubao):"
echo "  python3 \"$dest/github-safe-fetch/scripts/mcp_server.py\" --selftest"
echo "  setup examples: $dest/github-safe-fetch/references/mcp.md"
