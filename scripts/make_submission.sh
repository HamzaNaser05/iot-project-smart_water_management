#!/usr/bin/env bash
# Builds dist/Smart_Water_Management.zip for submission.
# With Mosquitto + Node-RED running it also refreshes the evidence (test results, CSV exports, gap check).
# The archive never contains .env, secrets.h, the database or build folders, and the script aborts
# if any password from .env appears in the files about to be zipped.
#   bash scripts/make_submission.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
NAME=Smart_Water_Management
STAGE="$ROOT/dist/$NAME"
rm -rf "$STAGE" "dist/$NAME.zip"
mkdir -p "$STAGE" docs/evidence

# ---- 1. evidence (best effort: skipped if the services are not running)
if curl -sf -o /dev/null http://127.0.0.1:1880/swm/api/status; then
  echo "refreshing evidence from the running system..."
  bash scripts/run_tests.sh > docs/evidence/test_results.txt 2>&1 && echo "  tests: all passed" \
    || echo "  tests: FAILURES, see docs/evidence/test_results.txt"
  for t in telemetry alerts commands; do
    curl -sf "http://127.0.0.1:1880/swm/export/$t?days=30" -o "docs/evidence/export_$t.csv"
  done
  python3 -I scripts/check_gaps.py --minutes 1440 > docs/evidence/gap_check.txt || true
  curl -sf http://127.0.0.1:1880/swm/api/status | python3 -I -m json.tool > docs/evidence/api_status.json || true
else
  echo "Node-RED not reachable: keeping the existing evidence files"
fi
[ -f logs/broker_session.log ] && cp logs/broker_session.log docs/evidence/broker_session.log

# ---- 2. documents
bash scripts/build_docs.sh

# Every picture the report uses must exist and must not be the "Screenshot missing" placeholder (1400x700)
for img in $(grep -oE '\]\([^)]+\.png\)' docs/report.md | tr -d '()]'); do
  [ -f "docs/$img" ] || { echo "ABORT: docs/$img is missing"; exit 1; }
  if [ "$(identify -format '%wx%h' "docs/$img")" = 1400x700 ]; then echo "WARNING: docs/$img is still a placeholder"; fi
done
if grep -nE '_{6,}|class="todo"' docs/report.md; then echo "WARNING: the report still has the blanks listed above"; fi

# ---- 3. copy the deliverables
copy() { mkdir -p "$STAGE/$(dirname "$1")"; cp -r "$1" "$STAGE/$1"; }
for f in README.md PROJECT_PLAN.md WINDOWS_SETUP.md .env.example .gitignore .gitattributes \
         config scripts tests/conftest.py tests/requirements.txt tests/test_broker.py \
         tests/test_backend_e2e.py tests/nodered_functions.test.js tests/firmware \
         node-red/build_flows.py node-red/flows.json node-red/deploy.py \
         firmware/platformio.ini firmware/wokwi.toml firmware/diagram.json firmware/src firmware/chips \
         docs/report.pdf docs/report.docx docs/slides.pdf docs/report.md docs/slides.html docs/print.css \
         docs/architecture.svg docs/architecture.png \
         docs/mqtt_design.svg docs/mqtt_design.png docs/breadboard_wiring.md docs/screenshots docs/evidence; do
  if [ -e "$f" ]; then copy "$f"; else echo "ABORT: $f is missing"; exit 1; fi
done
mkdir -p "$STAGE/firmware/include"
find firmware/include -maxdepth 1 -type f ! -name secrets.h -exec cp {} "$STAGE/firmware/include/" \;
# put the two main documents at the top level too, so they are easy to find
cp docs/report.pdf "$STAGE/Report_$NAME.pdf"
cp docs/slides.pdf "$STAGE/Presentation_$NAME.pdf"

# ---- 4. safety: no secrets inside
if [ -f .env ]; then
  while IFS='=' read -r key value; do
    case "$key" in *PASS) [ -n "$value" ] && grep -rqF -- "$value" "$STAGE" && {
      echo "ABORT: the value of $key was found in the staged files"; rm -rf "$STAGE"; exit 1; } ;; esac
  done < .env
fi
for bad in .env secrets.h water.db; do
  if find "$STAGE" -name "$bad" | grep -q .; then echo "ABORT: $bad staged"; exit 1; fi
done

# ---- 5. zip
(cd dist && zip -qr "$NAME.zip" "$NAME")
rm -rf "$STAGE"
echo "created dist/$NAME.zip ($(du -h "dist/$NAME.zip" | cut -f1))"
unzip -l "dist/$NAME.zip" | tail -1
