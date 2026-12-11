#!/usr/bin/env bash
set -euo pipefail

# FD Map installer
# Usage: ./install.sh

REPO_URL_DEFAULT="https://github.com/wsuits6/wsuits6-FDmap.git"
INSTALL_DIR_DEFAULT="$HOME/.fdmap"
BIN_DIR_DEFAULT="$HOME/.local/bin"

REPO_URL="${FDMAP_REPO_URL:-$REPO_URL_DEFAULT}"
INSTALL_DIR="${FDMAP_INSTALL_DIR:-$INSTALL_DIR_DEFAULT}"
BIN_DIR="${FDMAP_BIN_DIR:-$BIN_DIR_DEFAULT}"
APP_DIR="$HOME/.local/share/applications"
ICON_DIR="$HOME/.local/share/icons/hicolor/512x512/apps"

info() { printf "\033[1;34m[fdmap]\033[0m %s\n" "$*"; }
warn() { printf "\033[1;33m[fdmap]\033[0m %s\n" "$*"; }
err() { printf "\033[1;31m[fdmap]\033[0m %s\n" "$*" >&2; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || { err "Missing required command: $1"; exit 1; }
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
LOCAL_SOURCE=""
if [ -f "$SCRIPT_DIR/cli/pyproject.toml" ] && [ -f "$SCRIPT_DIR/dashboard/package.json" ]; then
  LOCAL_SOURCE="$SCRIPT_DIR"
fi

need_cmd python3
need_cmd git

PY_OK="$(python3 -c 'import sys; print(1 if sys.version_info >= (3,10) else 0)')"
if [ "$PY_OK" != "1" ]; then
  err "Python 3.10+ is required."
  exit 1
fi

mkdir -p "$BIN_DIR" "$APP_DIR" "$ICON_DIR"

if [ -n "$LOCAL_SOURCE" ]; then
  info "Installing from local source: $LOCAL_SOURCE"
  SRC="$LOCAL_SOURCE"
else
  info "Installing from git: $REPO_URL"
  if [ -d "$INSTALL_DIR/.git" ]; then
    info "Updating existing install at $INSTALL_DIR"
    git -C "$INSTALL_DIR" pull --ff-only
  else
    rm -rf "$INSTALL_DIR"
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
  fi
  SRC="$INSTALL_DIR"
fi

info "Setting up Python virtual environment"
python3 -m venv "$SRC/.venv"
"$SRC/.venv/bin/python" -m pip install --upgrade pip >/dev/null
"$SRC/.venv/bin/python" -m pip install -e "$SRC/cli"

info "Installing Playwright Chromium browser"
"$SRC/.venv/bin/python" -m playwright install chromium

if command -v npm >/dev/null 2>&1; then
  info "Building dashboard"
  (cd "$SRC/dashboard" && npm install && npm run build)
else
  warn "npm not found; skipping dashboard build. Install Node.js/npm then run: (cd \"$SRC/dashboard\" && npm install && npm run build)"
fi

info "Installing icon"
if [ -f "$SRC/fd-map-logo.png" ]; then
  cp "$SRC/fd-map-logo.png" "$ICON_DIR/fdmap.png"
fi

info "Creating launcher: $BIN_DIR/fdmap"
cat > "$BIN_DIR/fdmap" <<LAUNCH
#!/usr/bin/env bash
set -euo pipefail
SRC="$SRC"
exec "\$SRC/.venv/bin/fdmap" "\$@"
LAUNCH
chmod +x "$BIN_DIR/fdmap"

info "Creating desktop entry"
cat > "$APP_DIR/fdmap.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=FD Map
Comment=Visual frontend screen-mapping and inspection tool
Exec=$BIN_DIR/fdmap run
Path=$HOME
Icon=$ICON_DIR/fdmap.png
Terminal=true
Categories=Development;WebDevelopment;
Keywords=frontend;screenshot;map;routes;ui;
DESKTOP
chmod +x "$APP_DIR/fdmap.desktop" || true

if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    warn "$BIN_DIR is not on PATH. Add: export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

info "Done. Run: fdmap scan http://localhost:5173  then  fdmap run"
