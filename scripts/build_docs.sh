#!/usr/bin/env bash
# Builds docs/report.pdf and docs/report.docx (from docs/report.md) and docs/slides.pdf (from docs/slides.html) with pandoc + headless Chrome.
#   bash scripts/build_docs.sh
set -euo pipefail
cd "$(dirname "$0")/../docs"
CHROME=$(command -v google-chrome || command -v chromium || command -v chromium-browser)

# A screenshot that has not been taken yet becomes a visible placeholder instead of breaking the build
mkdir -p screenshots
for img in dashboard_live dashboard_history dashboard_alerts dashboard_control wokwi_circuit; do
  if [ ! -f "screenshots/$img.png" ]; then
    convert -size 1400x700 xc:'#f2f4f7' -fill '#8a5a00' -gravity center -pointsize 40 \
      -annotate 0 "Screenshot missing:\ndocs/screenshots/$img.png" "screenshots/$img.png"
    echo "placeholder created for screenshots/$img.png"
  fi
done

pandoc report.md -s --embed-resources --css print.css --metadata pagetitle="Smart Water Management - Report" -o report.html
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf=report.pdf "file://$PWD/report.html" 2>/dev/null
"$CHROME" --headless=new --disable-gpu --no-pdf-header-footer --print-to-pdf=slides.pdf "file://$PWD/slides.html" 2>/dev/null
python3 ../scripts/build_docx.py
rm -f report.html
pdfinfo report.pdf | grep Pages | sed 's/^/report.pdf /'
pdfinfo slides.pdf | grep Pages | sed 's/^/slides.pdf /'
