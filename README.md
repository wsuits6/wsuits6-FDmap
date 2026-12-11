# FD Map

Visual frontend screen-mapping and inspection tool.

FD Map scans an existing frontend application, captures real rendered screens (desktop and mobile), and generates a visual map of screen nodes connected by navigation relationships.

## What it does

- Captures actual browser-rendered screenshots with Playwright
- Organizes screens into a visual map
- Shows desktop and mobile captures
- Draws navigation arrows from configured/discovered route links
- Opens full-page screenshot previews for inspection

Screenshots are the source of truth. FD Map does not recreate your UI.

## Requirements

- Python 3.10+
- Node.js 18+ (to build the dashboard)
- Playwright + Chromium

## Setup

```bash
# 1) Install the CLI (from repo root)
python3 -m pip install -e ./cli

# 2) Install Playwright browser
python3 -m playwright install chromium

# 3) Build the dashboard
cd dashboard
npm install
npm run build
cd ..
```

## Configure a project

Create an `fdmap.config.json` in the frontend project you want to map (or anywhere you want outputs saved):

```json
{
  "name": "My Frontend",
  "baseUrl": "http://localhost:5173",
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

Notes:
- `routes` is the reliable source of screens to capture.
- `connections` are explicit navigation relationships (optional). FD Map also infers internal anchor links between configured routes during scan.
- Outputs (`captures/`, `manifest.json`, `reports/`) are written next to the config file.

## CLI

```bash
fdmap doctor --config ./fdmap.config.json   # check environment/config/target
fdmap scan --config ./fdmap.config.json     # capture screens + generate manifest
fdmap open --config ./fdmap.config.json     # open the dashboard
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

## Limitations (v1)

- No simulated login/session replay
- No clicking inside captured screenshots
- No full browser-session replay or journey simulation
- Routes requiring auth/dynamic state should be captured by pointing at an accessible environment or by extending config in a future version

## Development

Dashboard dev server (loads a manifest URL):

```bash
cd dashboard
npm run dev
# open http://localhost:5174/?project=http://127.0.0.1:4173/project/manifest.json
```

---

By WSUITS6.
