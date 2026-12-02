#!/usr/bin/env bash
# Build a macOS .dmg with Saint Martin ANP.app (bundled CPython inside) and
# examples/ + bin/ wrappers outside the .app.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$SCRIPT_DIR/common.sh"

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "build-macos-app.sh must run on macOS" >&2
  exit 1
fi

ROOT="$(repo_root)"
VERSION="$(smanp_version)"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64) ARCH_LABEL="x86_64"; PBS_TRIPLE="x86_64-apple-darwin" ;;
  arm64) ARCH_LABEL="arm64"; PBS_TRIPLE="aarch64-apple-darwin" ;;
  *) echo "Unsupported arch: $ARCH" >&2; exit 1 ;;
esac

OUT_DIR="${ROOT}/dist"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/smanp-mac.XXXXXX")"
DMG_ROOT="$STAGE/dmg"
APP_NAME="Saint Martin ANP.app"
APP="$DMG_ROOT/$APP_NAME"
CONTENTS="$APP/Contents"
MACOS="$CONTENTS/MacOS"
RES="$CONTENTS/Resources"
RUNTIME="$RES/runtime"
ICON_SRC="$(smanp_icon_src)"
DMG_NAME="smanp-${VERSION}-macos-${ARCH_LABEL}.dmg"

cleanup() { rm -rf "$STAGE"; }
trap cleanup EXIT

echo "Staging macOS app in $STAGE ($ARCH_LABEL)"
mkdir -p "$MACOS" "$RUNTIME" "$DMG_ROOT/bin" "$DMG_ROOT/examples"

smanp_fetch_python "$RUNTIME" "$PBS_TRIPLE"
smanp_pip_install_project "$RUNTIME"
smanp_materialize_icon "$RUNTIME"
# Keep pip available for rare repairs; still drop caches
find "$RUNTIME" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true

# App icon (.icns)
ICONSET="$STAGE/AppIcon.iconset"
mkdir -p "$ICONSET"
for sz in 16 32 128 256 512; do
  sips -z "$sz" "$sz" "$ICON_SRC" --out "$ICONSET/icon_${sz}x${sz}.png" >/dev/null
  sips -z $((sz * 2)) $((sz * 2)) "$ICON_SRC" --out "$ICONSET/icon_${sz}x${sz}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$RES/AppIcon.icns"

# GUI launcher → bundled smanp-ui
cat > "$MACOS/Saint Martin ANP" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="$HERE/../Resources/runtime"
export PATH="$RUNTIME/bin:$PATH"
exec "$RUNTIME/bin/smanp-ui" "$@"
EOF
chmod 755 "$MACOS/Saint Martin ANP"

# CLI helpers inside the app (optional)
cat > "$MACOS/smanp" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="$HERE/../Resources/runtime"
exec "$RUNTIME/bin/smanp" "$@"
EOF
cat > "$MACOS/smanp-ui" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RUNTIME="$HERE/../Resources/runtime"
exec "$RUNTIME/bin/smanp-ui" "$@"
EOF
chmod 755 "$MACOS/smanp" "$MACOS/smanp-ui"

# Top-level bin wrappers (outside .app)
cat > "$DMG_ROOT/bin/smanp" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/../Saint Martin ANP.app"
exec "$APP/Contents/MacOS/smanp" "$@"
EOF
cat > "$DMG_ROOT/bin/smanp-ui" <<'EOF'
#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/../Saint Martin ANP.app"
exec "$APP/Contents/MacOS/smanp-ui" "$@"
EOF
chmod 755 "$DMG_ROOT/bin/smanp" "$DMG_ROOT/bin/smanp-ui"

"$SCRIPT_DIR/copy-examples.sh" "$DMG_ROOT/examples"

cat > "$CONTENTS/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>en</string>
  <key>CFBundleExecutable</key>
  <string>Saint Martin ANP</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>com.smmaths.smanp</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>Saint Martin ANP</string>
  <key>CFBundleDisplayName</key>
  <string>Saint Martin ANP</string>
  <key>CFBundleGetInfoString</key>
  <string>Saint Martin ANP — Agentic Analytic Network Process</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>${VERSION}</string>
  <key>CFBundleVersion</key>
  <string>${VERSION}</string>
  <key>LSMinimumSystemVersion</key>
  <string>12.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

cat > "$DMG_ROOT/README.txt" <<EOF
Saint Martin ANP ${VERSION} (${ARCH_LABEL})
Agentic Analytic Network Process — Saint Martin Mathematics

Contents
--------
• Saint Martin ANP.app — double-click to open the desktop UI
• examples/ — sample .smanp models and SuperDecisions .sdmod import sources
• bin/smanp , bin/smanp-ui — CLI entry points (for agents / Terminal)

First launch (unsigned build)
-----------------------------
This build is not notarized. If macOS blocks the app:
  1. Right-click Saint Martin ANP.app → Open
  2. Confirm Open in the dialog
Or remove quarantine after mounting/copying:
  xattr -dr com.apple.quarantine "/path/to/Saint Martin ANP.app"

CLI on PATH
-----------
export PATH="/path/to/this/folder/bin:\$PATH"
smanp --help

Examples live next to the app (not inside the .app bundle).
EOF

# Assemble DMG
mkdir -p "$OUT_DIR"
VOL="Saint Martin ANP"
RW_DMG="$STAGE/pack.dmg"
rm -f "$RW_DMG" "$OUT_DIR/$DMG_NAME"
hdiutil create -fs HFS+ -format UDRW -volname "$VOL" -srcfolder "$DMG_ROOT" "$RW_DMG"
# Compact to compressed read-only
hdiutil convert "$RW_DMG" -format UDZO -imagekey zlib-level=9 -o "$OUT_DIR/$DMG_NAME"
echo "Built $OUT_DIR/$DMG_NAME ($(du -h "$OUT_DIR/$DMG_NAME" | cut -f1))"

# Smoke CLI from staged tree before cleanup (runtime still present)
"$RUNTIME/bin/smanp" --help >/dev/null
echo "Smoke: smanp --help OK"
