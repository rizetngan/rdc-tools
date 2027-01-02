#!/bin/sh
# Standalone official CLI, user-invoked foreground session, not managed by RDC Tools.
set -eu
if ! command -v npx >/dev/null 2>&1; then
  echo "Node.js 22.12 or newer is required. Install it from https://nodejs.org/." >&2
  exit 1
fi
exec npx --yes @wonderwhy-er/desktop-commander@latest remote
