# FD Map

<p align="center">
  <img src="./fd-map-logo.png" alt="FD Map logo" width="140" />
</p>

Visual frontend screen-mapping and inspection tool.

FD Map scans an existing frontend application, captures real rendered screens (desktop and mobile), and generates a visual map of screen nodes connected by navigation relationships.

## How it works

1. **Scan** a frontend URL. FD Map creates `fdmap.config.json` (if missing), discovers same-origin routes, opens each route with Playwright, waits for content to settle, and captures full-page desktop/mobile screenshots.
2. **Map**. It writes `manifest.json` and `reports/scan-report.json`, then renders real screenshot nodes and navigation arrows.
3. **Inspect**. Open the dashboard and click any node to view the full screenshot.

Screenshots are the source of truth. FD Map does not recreate your UI.

## Install (Bash)

```bash
git clone https://github.com/wsuits6/wsuits6-FDmap.git
cd wsuits6-FDmap
./install.sh
export PATH="$HOME/.local/bin:$PATH"   # if needed
```

## Use

Run this in your frontend project:

```bash
fdmap
```

FD Map detects a package manager's `dev` or `start` script (or serves a root `index.html`), starts the frontend in the background, discovers and captures routes, and opens the visual map. If the configured port is busy, it starts on the next available port. A server started by FD Map stays available while the map is open and stops when you press Ctrl+C. Its output is saved to `.fdmap/dev-server.log`. Use `fdmap scan http://localhost:5173` to specify a URL, or `fdmap run` to reopen an existing map.

## Useful options

```bash
fdmap scan http://localhost:5173 --max-pages 80
fdmap scan http://localhost:5173 --timeout 60000
fdmap scan --storage-state ./playwright-state.json
fdmap scan --start-command "npm run dev -- --port 5173"
fdmap scan --no-open
fdmap run --port 4173
fdmap update
```

`fdmap update` fetches release tags, switches to the newest stable `vMAJOR.MINOR.PATCH` release, and reinstalls FD Map and its dashboard. It refuses to update if tracked local changes would be overwritten.

## Config (auto-created)

`fdmap.config.json` is created on first scan. You can edit it to control depth and noise:

```json
{
  "name": "My Frontend",
  "baseUrl": "http://localhost:5173",
  "discover": true,
  "maxPages": null,
  "sameOriginOnly": true,
  "exclude": ["/logout", "/api/*"],
  "routes": [{ "id": "home", "path": "/", "name": "Home" }],
  "connections": []
}
```

- `discover: true` crawls internal links from captured pages (same-origin) to find more screens. By default FD Map does not cap route discovery; use `--max-pages` or set `maxPages` to cap a very large app.
- Add important protected/hidden routes manually to `routes`.
- `--storage-state` accepts a Playwright storage-state JSON file so scans can access routes behind login. Keep that file private and out of version control.
- Use `exclude` to skip noisy paths.

## Output

```text
fdmap.config.json
captures/desktop/*.png
captures/mobile/*.png
manifest.json
reports/scan-report.json
```

## Notes

- Automatic dev-server detection supports Node projects with a `dev` script and static projects with a root `index.html`; use `--start-command` for other stacks.
- No login automation, no iframe replay, no clicking inside screenshots.
- HTTP 4xx/5xx and empty-render pages are marked failed (screenshot still saved when possible). Authenticated pages require a valid storage-state file.

---

By WSUITS6.
