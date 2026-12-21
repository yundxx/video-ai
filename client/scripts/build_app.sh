#!/bin/bash
# Build a runnable, ad-hoc signed local .app bundle from the SwiftPM executable.
set -euo pipefail
CLIENT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$CLIENT_DIR"
if ! swift build --disable-sandbox >/dev/null; then
  echo "swift build failed" >&2
  exit 1
fi
BIN_DIR="$(swift build --show-bin-path --disable-sandbox 2>/dev/null)"
APP="$BIN_DIR/CloudCut AI.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$BIN_DIR/YunjianApp" "$APP/Contents/MacOS/YunjianApp"
cp -R "$BIN_DIR/YunjianDesktop_YunjianApp.bundle" "$APP/Contents/Resources/"
RESOURCE_BUNDLE="$APP/Contents/Resources/YunjianDesktop_YunjianApp.bundle"
rm -f "$RESOURCE_BUNDLE/three.core.js" "$RESOURCE_BUNDLE/three.module.js"
cp "$CLIENT_DIR/Sources/YunjianApp/Resources/Intro/intro.html" "$RESOURCE_BUNDLE/intro.html"
cp "$CLIENT_DIR/Sources/YunjianApp/Resources/Intro/three.bundle.js" "$RESOURCE_BUNDLE/three.bundle.js"
cp "$CLIENT_DIR/Sources/YunjianApp/Resources/Intro/THREE-LICENSE.txt" "$RESOURCE_BUNDLE/THREE-LICENSE.txt"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>云剪 AI</string>
  <key>CFBundleDisplayName</key><string>云剪 AI</string>
  <key>CFBundleExecutable</key><string>YunjianApp</string>
  <key>CFBundleIdentifier</key><string>ai.cloudcut.desktop</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.2.0</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>LSMinimumSystemVersion</key><string>14.0</string>
  <key>LSApplicationCategoryType</key><string>public.app-category.video</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict>
</plist>
PLIST
codesign --force --deep --sign - "$APP" >/dev/null
echo "$APP"
