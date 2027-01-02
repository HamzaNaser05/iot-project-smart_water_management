#!/usr/bin/env bash
# Compile the YF-S201 custom chip (C) to WebAssembly with Wokwi's official clang image.
# Output: firmware/chips/yf-s201.chip.wasm (+ .chip.json copied next to it, as wokwi.toml expects)
# Usage:  bash scripts/build_chip.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CHIP_DIR="$ROOT/firmware/chips/yf-s201"
OUT_DIR="$ROOT/firmware/chips"

docker run --rm -u "$(id -u):$(id -g)" -v "$CHIP_DIR":/src wokwi/builder-clang-wasm:latest \
  clang --target=wasm32-unknown-wasi --sysroot /opt/wasi-libc \
        -nostartfiles -Wl,--import-memory -Wl,--export-table -Wl,--no-entry \
        -O2 -Wall -Wno-unused-function -Werror \
        -o /src/yf-s201.chip.wasm /src/yf-s201.chip.c

mv "$CHIP_DIR/yf-s201.chip.wasm" "$OUT_DIR/yf-s201.chip.wasm"
cp "$CHIP_DIR/yf-s201.chip.json" "$OUT_DIR/yf-s201.chip.json"
echo "built $OUT_DIR/yf-s201.chip.wasm ($(stat -c %s "$OUT_DIR/yf-s201.chip.wasm") bytes)"
