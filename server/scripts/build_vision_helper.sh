#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$ROOT/.tools/bin" "$ROOT/.tools/build/vision"
xcrun --sdk macosx swiftc -O -framework Vision -framework AppKit -framework Foundation \
  "$ROOT/server/scripts/vision_helper.swift" -o "$ROOT/.tools/bin/cloudcut-vision"
echo "$ROOT/.tools/bin/cloudcut-vision"
