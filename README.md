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

## Use (2 commands)

In your frontend project (while the frontend is running):

```bash
fdmap scan http://localhost:5173
fdmap run
```

That’s it. `scan` creates `fdmap.config.json`, captures screens, and generates the manifest. `run` opens the visual map.

## Useful options

```bash
fdmap scan http://localhost:5173 --max-pages 80
fdmap scan http://localhost:5173 --timeout 60000
fdmap run --port 4173
```

## Config (auto-created)

`fdmap.config.json` is created on first scan. You can edit it to control depth and noise:

```json
{
  "name": "My Frontend",
  "baseUrl": "http://localhost:5173",
  "discover": true,
  "maxPages": 60,
  "sameOriginOnly": true,
  "exclude": ["/logout", "/api/*"],
  "routes": [{ "id": "home", "path": "/", "name": "Home" }],
  "connections": []
}
```

- `discover: true` crawls internal links from captured pages (same-origin) to find more screens.
- Add important protected/hidden routes manually to `routes`.
- Use `exclude` to skip noisy paths.

## Output

```text
fdmap.config.json
captures/desktop/*.png
captures/mobile/*.png
manifest.json
reports/scan-report.json
```

## Notes / v1 limits

- Works best on public/accessible routes. Auth-gated pages may fail or redirect.
- No login automation, no iframe replay, no clicking inside screenshots.
- HTTP 4xx/5xx and empty-render pages are marked failed (screenshot still saved when possible).

---

By WSUITS6.
