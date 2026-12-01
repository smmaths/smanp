#!/usr/bin/env bash
# Shared helpers for Option B packaging scripts.
# shellcheck disable=SC2034

packaging_root() {
  cd "$(dirname "${BASH_SOURCE[0]}")" && pwd
}

repo_root() {
  cd "$(packaging_root)/.." && pwd
}

smanp_version() {
  local root
  root="$(repo_root)"
  python3 -c "import tomllib; print(tomllib.load(open('${root}/pyproject.toml','rb'))['project']['version'])" 2>/dev/null \
    || python3 -c "import re; print(re.search(r'version\\s*=\\s*\\\"([^\\\"]+)\\\"', open('${root}/pyproject.toml').read()).group(1))"
}

smanp_icon_src() {
  local root
  root="$(repo_root)"
  if [[ -f "$root/icons-research/option-chrome-arrows-wave-center.png" ]]; then
    echo "$root/icons-research/option-chrome-arrows-wave-center.png"
    return
  fi
  if [[ -f "$root/smanp/resources/app-icon.png" ]]; then
    # May be a symlink — resolve if possible
    if command -v readlink >/dev/null 2>&1; then
      readlink -f "$root/smanp/resources/app-icon.png" 2>/dev/null \
        || echo "$root/smanp/resources/app-icon.png"
    else
      echo "$root/smanp/resources/app-icon.png"
    fi
    return
  fi
  echo "Missing app icon (icons-research/option-chrome-arrows-wave-center.png)" >&2
  return 1
}

# Map uname/arch to python-build-standalone triple fragment.
# Usage: smanp_pbs_triple
# Prints e.g. x86_64-unknown-linux-gnu
smanp_pbs_triple() {
  local os arch
  os="$(uname -s)"
  arch="$(uname -m)"
  case "$os" in
    Linux)
      case "$arch" in
        x86_64|amd64) echo "x86_64-unknown-linux-gnu" ;;
        aarch64|arm64) echo "aarch64-unknown-linux-gnu" ;;
        *) echo "Unsupported Linux arch: $arch" >&2; return 1 ;;
      esac
      ;;
    Darwin)
      case "$arch" in
        x86_64) echo "x86_64-apple-darwin" ;;
        arm64|aarch64) echo "aarch64-apple-darwin" ;;
        *) echo "Unsupported macOS arch: $arch" >&2; return 1 ;;
      esac
      ;;
    *)
      echo "Unsupported OS for common.sh fetch: $os" >&2
      return 1
      ;;
  esac
}

# Download and extract install_only CPython into DEST (contents of python/ at DEST).
# Usage: smanp_fetch_python DEST [triple]
smanp_fetch_python() {
  local dest="${1:?dest}"
  local triple="${2:-}"
  local root tag ver base cache url archive name
  root="$(repo_root)"
  # shellcheck source=/dev/null
  source "$(packaging_root)/python-standalone.env"
  tag="$SMANP_PBS_TAG"
  ver="$SMANP_PBS_VERSION"
  base="$SMANP_PBS_BASE_URL"
  if [[ -z "$triple" ]]; then
    triple="$(smanp_pbs_triple)"
  fi
  name="cpython-${ver}+${tag}-${triple}-install_only.tar.gz"
  url="${base}/${tag}/${name}"
  cache="${SMANP_PBS_CACHE:-$root/dist/cache/python-standalone}"
  mkdir -p "$cache" "$dest"
  archive="$cache/$name"
  if [[ ! -f "$archive" ]]; then
    echo "Downloading $url"
    curl -fL --retry 3 -o "$archive.partial" "$url"
    mv "$archive.partial" "$archive"
  else
    echo "Using cached $archive"
  fi
  local tmp
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/smanp-py.XXXXXX")"
  tar -xzf "$archive" -C "$tmp"
  # install_only → top-level python/
  if [[ -d "$tmp/python" ]]; then
    # Copy contents into dest
    shopt -s dotglob nullglob
    cp -a "$tmp/python"/* "$dest"/
    shopt -u dotglob nullglob
  else
    echo "Unexpected archive layout in $name" >&2
    rm -rf "$tmp"
    return 1
  fi
  rm -rf "$tmp"
  if [[ ! -x "$dest/bin/python3" && ! -x "$dest/bin/python" ]]; then
    echo "No python binary under $dest/bin" >&2
    return 1
  fi
}

# Replace pip console scripts with relocatable wrappers (shebangs otherwise
# bake in the staging path, e.g. /tmp/.../bin/python3).
smanp_fix_unix_entrypoints() {
  local dest="${1:?dest}"
  local bindir="$dest/bin"
  [[ -d "$bindir" ]] || return 0
  if [[ -f "$bindir/smanp" ]]; then
    cat > "$bindir/smanp" <<'EOF'
#!/bin/sh
HERE="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
exec "$HERE/python3" -m smanp.cli.main "$@"
EOF
    chmod 755 "$bindir/smanp"
  fi
  if [[ -f "$bindir/smanp-ui" ]]; then
    cat > "$bindir/smanp-ui" <<'EOF'
#!/bin/sh
HERE="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
exec "$HERE/python3" -m smanp.ui.app "$@"
EOF
    chmod 755 "$bindir/smanp-ui"
  fi
}

# Install the local smanp project into an embedded Python prefix at DEST.
smanp_pip_install_project() {
  local dest="${1:?dest}"
  local root
  root="$(repo_root)"
  local py="$dest/bin/python3"
  [[ -x "$py" ]] || py="$dest/bin/python"
  "$py" -m ensurepip --upgrade 2>/dev/null || true
  "$py" -m pip install -U pip wheel
  "$py" -m pip install --no-cache-dir "$root"
  smanp_fix_unix_entrypoints "$dest"
}

# Materialize app-icon.png inside site-packages after install.
smanp_materialize_icon() {
  local dest="${1:?dest}"
  local icon
  icon="$(smanp_icon_src)"
  local site_icon
  site_icon="$(find "$dest" -path '*/smanp/resources/app-icon.png' | head -n1)"
  if [[ -z "$site_icon" ]]; then
    echo "Could not find smanp/resources/app-icon.png under $dest" >&2
    return 1
  fi
  rm -f "$site_icon"
  cp -f "$icon" "$site_icon"
}

# Strip pip/setuptools caches from an embedded prefix (optional size win).
smanp_trim_runtime() {
  local dest="${1:?dest}"
  rm -rf "$dest/lib"/python*/site-packages/pip \
         "$dest/lib"/python*/site-packages/setuptools \
         "$dest/lib"/python*/site-packages/wheel \
         "$dest/lib"/python*/ensurepip 2>/dev/null || true
  find "$dest" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
}
