#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
mkdir -p "$ROOT/.tools/bin"
xcrun --sdk macosx swiftc -O -framework AVFoundation -framework Foundation \
  "$ROOT/server/scripts/tts_helper.swift" -o "$ROOT/.tools/bin/cloudcut-tts"
echo "$ROOT/.tools/bin/cloudcut-tts"
