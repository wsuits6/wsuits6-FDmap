#!/usr/bin/env bash
set -euo pipefail

# FD Map installer (local repo install)
# Usage:
#   ./install.sh
#   curl -fsSL <raw-url>/install.sh | bash   (when run from a cloned repo context, prefer local ./install.sh)

REPO_URL_DEFAULT="https://github.com/wsuits6/wsuits6-FDmap.git"
INSTALL_DIR_DEFAULT="$HOME/.fdmap"
BIN_DIR_DEFAULT="$HOME/.local/bin"

REPO_URL="${FDMAP_REPO_URL:-$REPO_URL_DEFAULT}"
INSTALL_DIR="${FDMAP_INSTALL_DIR:-$INSTALL_DIR_DEFAULT}"
BIN_DIR="${FDMAP_BIN_DIR:-$BIN_DIR_DEFAULT}"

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

PY_VER="$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')"
PY_OK="$(python3 -c 'import sys; print(1 if sys.version_info >= (3,10) else 0)')"
if [ "$PY_OK" != "1" ]; then
  err "Python 3.10+ is required (found $PY_VER)."
  exit 1
fi

mkdir -p "$BIN_DIR"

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
  warn "npm not found; skipping dashboard build. Install Node.js/npm and run: (cd \"$SRC/dashboard\" && npm install && npm run build)"
fi

info "Creating launcher: $BIN_DIR/fdmap"
cat > "$BIN_DIR/fdmap" <<LAUNCH
#!/usr/bin/env bash
set -euo pipefail
SRC="$SRC"
exec "\$SRC/.venv/bin/fdmap" "\$@"
LAUNCH
chmod +x "$BIN_DIR/fdmap"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *)
    warn "$BIN_DIR is not on PATH."
    warn "Add this to your shell profile: export PATH=\"$BIN_DIR:\$PATH\""
    ;;
esac

info "Done. Run: fdmap --help"
