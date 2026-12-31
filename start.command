#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
    exec .venv/bin/python rdc_gui.pyw
fi
if command -v python3 >/dev/null 2>&1; then
    exec python3 rdc_gui.pyw
fi
echo "Python not found. Download the packaged macOS app or install Python 3.11+." >&2
exit 1
