#!/usr/bin/env bash
# Grafana has no image renderer: take the dashboard screenshot with a headless Chromium (lab host, lab running).
# Uses the Chromium that Playwright downloaded (override with CHROME=/path/to/chrome-headless-shell).
set -eu
CHROME=${CHROME:-$(find ~/.cache/ms-playwright -type f -path '*/chrome-headless-shell-linux64/chrome-headless-shell' | sort | head -1)}
mkdir -p docs/img
"$CHROME" --no-sandbox --disable-gpu --hide-scrollbars --window-size=1500,800 --virtual-time-budget=20000 \
  --screenshot="$PWD/docs/img/grafana-dashboard.png" \
  "http://127.0.0.1:3000/d/pco-net/company-network?orgId=1&kiosk&from=now-15m&to=now&refresh=5s" 2>&1 | tail -2
ls -l docs/img/grafana-dashboard.png
