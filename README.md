# FD Map

<p align="center">
  <img src="./fd-map-logo.png" alt="FD Map logo" width="140" />
</p>

Visual frontend screen-mapping and inspection tool.

FD Map scans an existing frontend application, captures real rendered screens (desktop and mobile), and generates a visual map of screen nodes connected by navigation relationships.

## How it works

1. **Configure** routes in `fdmap.config.json` (base URL + route list + optional connections).
2. **Scan** with Playwright: FD Map opens each route, waits for a stable render, captures full-page desktop and mobile screenshots, and records status/errors.
3. **Map**: it writes `manifest.json` and a scan report, then the dashboard renders real screenshot nodes and directional arrows.
4. **Inspect**: click any node to open the full captured screenshot in a read-only modal.

Screenshots are the source of truth. FD Map does not recreate your UI.

## Requirements

- Python 3.10+
- Node.js 18+ / npm (to build the dashboard)
- Playwright + Chromium (installed by the installer)

## Install (Bash)

```bash
git clone https://github.com/wsuits6/wsuits6-FDmap.git
cd wsuits6-FDmap
./install.sh
```

The installer creates a Python venv, installs the CLI, installs Chromium for Playwright, builds the dashboard, and places an `fdmap` launcher in `~/.local/bin`.

If `~/.local/bin` is not on your PATH:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Use on another frontend

1. Start the target frontend (example: `http://localhost:3000`).
2. Create `fdmap.config.json` in a folder where you want FD Map outputs:

```json
{
  "name": "My Frontend",
  "baseUrl": "http://localhost:3000",
  "routes": [
    { "id": "home", "path": "/", "name": "Home" },
    { "id": "login", "path": "/login", "name": "Login" },
    { "id": "dashboard", "path": "/dashboard", "name": "Dashboard" }
  ],
  "connections": [
    { "from": "home", "to": "login", "label": "Login" },
    { "from": "login", "to": "dashboard", "label": "Sign in" }
  ]
}
```

3. Check environment and target:

```bash
fdmap doctor --config ./fdmap.config.json
```

4. Scan routes and capture screenshots:

```bash
fdmap scan --config ./fdmap.config.json
```

5. Open the visual map:

```bash
fdmap open --config ./fdmap.config.json
```

## CLI

```bash
fdmap scan --config ./fdmap.config.json     # capture screens + generate manifest
fdmap open --config ./fdmap.config.json     # open dashboard
fdmap doctor --config ./fdmap.config.json   # verify setup
```

Options:
- `fdmap scan --timeout 30000` navigation timeout (ms)
- `fdmap open --port 4173` dashboard port

## Output

```text
captures/
  desktop/*.png
  mobile/*.png
manifest.json
reports/scan-report.json
```

## Notes / v1 limits

- Route list is explicit (reliable for v1). Internal links between configured routes are also discovered.
- No simulated login/session replay, no iframe app replay, no clicking inside screenshots.
- HTTP error pages (4xx/5xx) are captured but marked as failed in the report/manifest.

---

By WSUITS6.
