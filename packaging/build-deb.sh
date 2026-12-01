#!/usr/bin/env bash
# Build a local .deb that installs Saint Martin ANP under /opt/smanp
# with /usr/bin/smanp and /usr/bin/smanp-ui on PATH (for AI tools + desktop).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c "import tomllib; print(tomllib.load(open('$ROOT/pyproject.toml','rb'))['project']['version'])" 2>/dev/null \
  || python3 -c "import re; print(re.search(r'version\s*=\s*\"([^\"]+)\"', open('$ROOT/pyproject.toml').read()).group(1))")"
ARCH="$(dpkg --print-architecture)"
PKG_NAME="smanp"
DEB_NAME="${PKG_NAME}_${VERSION}_${ARCH}.deb"
OUT_DIR="${ROOT}/dist"
STAGE="$(mktemp -d "${TMPDIR:-/tmp}/smanp-deb.XXXXXX")"
cleanup() { rm -rf "$STAGE"; }
trap cleanup EXIT

PYTHON="${SMANP_DEB_PYTHON:-/usr/bin/python3.11}"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="/usr/bin/python3"
fi
if ! "$PYTHON" -c "import sys; assert sys.version_info >= (3, 10)"; then
  echo "Need Python >= 3.10 (tried $PYTHON)" >&2
  exit 1
fi

ICON_SRC="$ROOT/icons-research/option-chrome-arrows-wave-center.png"
if [[ ! -f "$ICON_SRC" ]]; then
  echo "Missing icon: $ICON_SRC" >&2
  exit 1
fi

echo "Staging in $STAGE"
echo "Python: $PYTHON"
echo "Version: $VERSION  Arch: $ARCH"

mkdir -p \
  "$STAGE/DEBIAN" \
  "$STAGE/opt/smanp" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/256x256/apps" \
  "$STAGE/usr/share/doc/${PKG_NAME}"

# Isolated app prefix
"$PYTHON" -m venv "$STAGE/opt/smanp"
# shellcheck disable=SC1091
source "$STAGE/opt/smanp/bin/activate"
pip install -U pip wheel
# Faster, smaller .deb: skip unused Qt WebEngine/PDF stacks.
pip install --no-cache-dir "$ROOT"
deactivate

# Pip wrote shebangs against the staging path; rewrite to the install prefix.
find "$STAGE/opt/smanp/bin" -type f -print0 | while IFS= read -r -d '' script; do
  if head -n1 "$script" | grep -qE '^#!.*/opt/smanp/bin/'; then
    sed -i '1s|^#!.*/opt/smanp/bin/|#!/opt/smanp/bin/|' "$script"
  fi
done

# Drop pip caches from the staged venv
rm -rf "$STAGE/opt/smanp/lib"/python*/site-packages/pip \
       "$STAGE/opt/smanp/lib"/python*/site-packages/setuptools \
       "$STAGE/opt/smanp/lib"/python*/site-packages/wheel \
       "$STAGE/opt/smanp/lib"/python*/site-packages/*dist-info/REQUESTED 2>/dev/null || true
find "$STAGE/opt/smanp" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true

# Materialize icon inside the installed package (dev tree uses a symlink).
SITE_ICON="$(find "$STAGE/opt/smanp/lib" -path '*/smanp/resources/app-icon.png' | head -n1)"
if [[ -z "$SITE_ICON" ]]; then
  echo "Could not find installed smanp/resources/app-icon.png" >&2
  exit 1
fi
rm -f "$SITE_ICON"
cp -f "$ICON_SRC" "$SITE_ICON"

# PATH wrappers
cat > "$STAGE/usr/bin/smanp" <<'EOF'
#!/bin/sh
exec /opt/smanp/bin/smanp "$@"
EOF
cat > "$STAGE/usr/bin/smanp-ui" <<'EOF'
#!/bin/sh
exec /opt/smanp/bin/smanp-ui "$@"
EOF
chmod 755 "$STAGE/usr/bin/smanp" "$STAGE/usr/bin/smanp-ui"

# Desktop entry + shared icon
cp -f "$ICON_SRC" "$STAGE/usr/share/icons/hicolor/256x256/apps/smanp.png"
cat > "$STAGE/usr/share/applications/smanp.desktop" <<EOF
[Desktop Entry]
Name=Saint Martin ANP
Comment=Analytic Network Process modeling — Saint Martin Mathematics
Exec=/usr/bin/smanp-ui
Icon=smanp
Terminal=false
Type=Application
Categories=Science;Education;Office;
Keywords=ANP;AHP;decision;priority;
StartupWMClass=smanp-ui
EOF

cp -f "$ROOT/README.md" "$STAGE/usr/share/doc/${PKG_NAME}/README"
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
Depends: libc6, libxcb1, libxkbcommon0, libglib2.0-0, libgl1, libegl1, libfontconfig1, libdbus-1-3, libxcb-cursor0
Recommends: libxcb-xinerama0, libxkbcommon-x11-0
Description: Saint Martin ANP — decision modeling CLI and desktop UI
 Analytic Network Process tool from Saint Martin Mathematics.
 Provides the \`smanp\` CLI (for agents and scripts) and \`smanp-ui\`
 desktop application. Installs under /opt/smanp with wrappers in /usr/bin.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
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
# gzip is much faster than xz on a ~Qt-sized tree; fine for local install testing.
dpkg-deb -Zgzip -z6 --root-owner-group --build "$STAGE" "$OUT_DIR/$DEB_NAME"
echo "Built $OUT_DIR/$DEB_NAME ($(du -h "$OUT_DIR/$DEB_NAME" | cut -f1))"
dpkg-deb -I "$OUT_DIR/$DEB_NAME"
echo
echo "Install with:"
echo "  sudo dpkg -i $OUT_DIR/$DEB_NAME"
echo "  sudo apt-get install -f   # if shared library deps are missing"
echo "Then:  which smanp && smanp --help"
