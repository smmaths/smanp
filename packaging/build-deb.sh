#!/usr/bin/env bash
# Build a .deb that installs Saint Martin ANP under /opt/smanp with a bundled
# portable CPython (no system Python required), PATH wrappers, desktop entry,
# and sample models under /usr/share/smanp/examples.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$SCRIPT_DIR/common.sh"

ROOT="$(repo_root)"
VERSION="$(smanp_version)"
ARCH="$(dpkg --print-architecture)"
PKG_NAME="smanp"
DEB_NAME="${PKG_NAME}_${VERSION}_${ARCH}.deb"
OUT_DIR="${ROOT}/dist"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/smanp-deb.XXXXXX")"
cleanup() { rm -rf "$STAGE"; }
trap cleanup EXIT

case "$ARCH" in
  amd64) PBS_TRIPLE="x86_64-unknown-linux-gnu" ;;
  arm64) PBS_TRIPLE="aarch64-unknown-linux-gnu" ;;
  *)
    echo "Unsupported Debian arch for bundled Python: $ARCH" >&2
    exit 1
    ;;
esac

ICON_SRC="$(smanp_icon_src)"

echo "Staging in $STAGE"
echo "Version: $VERSION  Arch: $ARCH  Triple: $PBS_TRIPLE"

mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/opt/smanp" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/256x256/apps" \
  "$STAGE/usr/share/doc/${PKG_NAME}" \
  "$STAGE/usr/share/smanp/examples"

smanp_fetch_python "$STAGE/opt/smanp" "$PBS_TRIPLE"
smanp_pip_install_project "$STAGE/opt/smanp"
smanp_materialize_icon "$STAGE/opt/smanp"
smanp_trim_runtime "$STAGE/opt/smanp"

# PATH wrappers (bundled interpreter)
cat > "$STAGE/usr/bin/smanp" <<'EOF'
#!/bin/sh
exec /opt/smanp/bin/smanp "$@"
EOF
cat > "$STAGE/usr/bin/smanp-ui" <<'EOF'
#!/bin/sh
exec /opt/smanp/bin/smanp-ui "$@"
EOF
chmod 755 "$STAGE/usr/bin/smanp" "$STAGE/usr/bin/smanp-ui"

cp -f "$ICON_SRC" "$STAGE/usr/share/icons/hicolor/256x256/apps/smanp.png"
cp -f "$ROOT/packaging/linux/smanp.desktop" "$STAGE/usr/share/applications/smanp.desktop"
# .smanp MIME type (application/x-smanp) so file managers offer smanp-ui
mkdir -p "$STAGE/usr/share/mime/packages"
cp -f "$ROOT/packaging/linux/smanp.xml" "$STAGE/usr/share/mime/packages/smanp.xml"

"$SCRIPT_DIR/copy-examples.sh" "$STAGE/usr/share/smanp/examples"

cp -f "$ROOT/README.md" "$STAGE/usr/share/doc/${PKG_NAME}/README"
cat >> "$STAGE/usr/share/doc/${PKG_NAME}/README" <<EOF

## Packaged examples
Sample \`.smanp\` models and SuperDecisions \`.sdmod\` import sources are installed at:
  /usr/share/smanp/examples/
EOF

cat > "$STAGE/usr/share/doc/${PKG_NAME}/copyright" <<EOF
Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/
Upstream-Name: Saint Martin ANP
Source: local

Files: *
Copyright: Saint Martin Mathematics
License: Proprietary
EOF

INSTALLED_SIZE="$(du -sk "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: ${PKG_NAME}
Version: ${VERSION}
Section: science
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Saint Martin Mathematics <support@smmaths.com>
Depends: libc6, libxcb1, libxkbcommon0, libglib2.0-0, libgl1, libegl1, libfontconfig1, libdbus-1-3, libxcb-cursor0, shared-mime-info
Recommends: libxcb-xinerama0, libxkbcommon-x11-0
Description: Saint Martin ANP — Agentic Analytic Network Process
 Analytic Network Process desktop app, library, and CLI from
 Saint Martin Mathematics. Provides the \`smanp\` CLI (for agents
 and scripts) and \`smanp-ui\` with a bundled Python runtime under
 /opt/smanp. Sample models: /usr/share/smanp/examples/
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-mime-database >/dev/null 2>&1; then
  update-mime-database /usr/share/mime || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
fi
exit 0
EOF
chmod 755 "$STAGE/DEBIAN/postinst"

mkdir -p "$OUT_DIR"
dpkg-deb -Zgzip -z6 --root-owner-group --build "$STAGE" "$OUT_DIR/$DEB_NAME"
echo "Built $OUT_DIR/$DEB_NAME ($(du -h "$OUT_DIR/$DEB_NAME" | cut -f1))"
dpkg-deb -I "$OUT_DIR/$DEB_NAME"
echo
echo "Install with:"
echo "  sudo dpkg -i $OUT_DIR/$DEB_NAME"
echo "  sudo apt-get install -f   # if shared library deps are missing"
echo "Then:  which smanp && smanp --help"
echo "Examples: /usr/share/smanp/examples/"
