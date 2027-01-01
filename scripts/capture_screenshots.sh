#!/usr/bin/env bash
# Saves a PNG of each dashboard page to docs/screenshots/ (headless Chrome; Node-RED must be running).
#   bash scripts/capture_screenshots.sh
set -euo pipefail
cd "$(dirname "$0")/.."
CHROME=$(command -v google-chrome || command -v chromium || command -v chromium-browser)
OUT=docs/screenshots
mkdir -p "$OUT"
PROFILE=$(mktemp -d)
trap 'rm -rf "$PROFILE"' EXIT
for page in live history alerts control; do
  case $page in live) H=820 ;; *) H=1240 ;; esac
  "$CHROME" --headless=new --disable-gpu --hide-scrollbars --user-data-dir="$PROFILE" \
    --window-size=1440,$H --virtual-time-budget=15000 \
    --screenshot="$OUT/dashboard_$page.png" "http://127.0.0.1:1880/dashboard/$page" 2>/dev/null
  echo "saved $OUT/dashboard_$page.png"
done
