#!/bin/bash
# Run the real XCTestCase methods when only CommandLineTools is installed.
# Uses Apple's open-source swift-corelibs-xctest (Apache-2.0) built into ignored .tools/;
# no fake assertions and no Apple Xcode installation are required.
set -euo pipefail
CLIENT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
REPO_ROOT="$(cd "$CLIENT_DIR/.." && pwd)"
TOOLS="$REPO_ROOT/.tools"
SRC="$TOOLS/src/swift-corelibs-xctest"
BUILD="$SRC/.build/arm64-apple-macosx/debug"
XCTEST_TAG="swift-6.0.3-RELEASE"

mkdir -p "$TOOLS/src" "$TOOLS/tmp" "$TOOLS/bin" \
  "$TOOLS/cache/clang-module" "$TOOLS/cache/swift-module" "$TOOLS/home/Library/Caches"
export CFFIXED_USER_HOME="$TOOLS/home"
export TMPDIR="$TOOLS/tmp"
export CLANG_MODULE_CACHE_PATH="$TOOLS/cache/clang-module"
export SWIFT_MODULECACHE_PATH="$TOOLS/cache/swift-module"

if [ ! -d "$SRC/.git" ]; then
  git clone --depth 1 --branch "$XCTEST_TAG" https://github.com/swiftlang/swift-corelibs-xctest.git "$SRC"
fi
if [ ! -f "$BUILD/libXCTest.dylib" ] || [ ! -f "$BUILD/Modules/XCTest.swiftmodule" ]; then
  # Swift 6/macOS compatibility for the swift-tools-version 4 manifest + hardened runtime loop names.
  python3 - "$SRC" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1]) / "Sources/XCTest/Public/Asynchronous"
p = root / "XCTWaiter.swift"
s = p.read_text().replace(
    "runLoop.run(mode: RunLoop.Mode.default, before:",
    'runLoop.run(mode: RunLoop.Mode(rawValue: "NSDefaultRunLoopMode"), before:',
)
p.write_text(s)
p = root / "XCTNSPredicateExpectation.swift"
s = p.read_text().replace(
    "runLoop.add(timer, forMode: .default)",
    'runLoop.add(timer, forMode: RunLoop.Mode(rawValue: "NSDefaultRunLoopMode"))',
)
p.write_text(s)
PY
  (cd "$SRC" && swift build --disable-sandbox \
    -Xswiftc -DUSE_FOUNDATION_FRAMEWORK \
    -Xswiftc -module-link-name -Xswiftc XCTest) >/dev/null
fi

# Compile the production core exactly as the desktop app uses it, then compile the real test source
# and an XCTMain entry point against the same XCTest module.
(cd "$CLIENT_DIR" && swift build --target YunjianCore --disable-sandbox) >/dev/null
CORE_BUILD="$CLIENT_DIR/.build/arm64-apple-macosx/debug"
mkdir -p "$TOOLS/bin"
/usr/bin/swiftc -emit-executable -module-name XCTestSuiteRunner \
  -I "$BUILD/Modules" -I "$CORE_BUILD/Modules" -L "$BUILD" -lXCTest \
  -Xlinker -rpath -Xlinker "$BUILD" \
  -o "$TOOLS/bin/xctest-suite-runner" \
  "$CLIENT_DIR/Tests/YunjianCoreTests/AppModelTests.swift" \
  "$CLIENT_DIR/Checks/XCTestSuiteRunner/main.swift" \
  "$CORE_BUILD"/YunjianCore.build/*.swift.o

"$TOOLS/bin/xctest-suite-runner"
