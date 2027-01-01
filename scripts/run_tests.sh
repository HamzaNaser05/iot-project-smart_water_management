#!/usr/bin/env bash
# Runs every automated check. Needs Mosquitto + Node-RED running (the Wokwi simulation is not needed).
#   bash scripts/run_tests.sh
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== Firmware leak rules + valve guard (compiled for the PC) =="
BIN=$(mktemp -d); trap 'rm -rf "$BIN"' EXIT
g++ -std=c++17 -Wall -Wextra -Werror -I tests/firmware/stubs -I firmware/include tests/firmware/test_leak_rules.cpp \
    firmware/src/leak_detector.cpp firmware/src/valve_guard.cpp firmware/src/app_types.cpp -o "$BIN/leak_rules"
"$BIN/leak_rules"
echo
echo "== Node-RED function unit tests (node) =="
node tests/nodered_functions.test.js
echo
echo "== Broker security + backend end-to-end tests (pytest) =="
.venv/bin/pytest tests/ -v
