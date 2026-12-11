import argparse
import json
import os
import shutil
import socket
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .config import ConfigError, load_config
from .scan_runner import run_scan


def _eprint(msg: str) -> None:
    print(msg, file=sys.stderr)


def _find_config(arg: str | None) -> Path:
    if arg:
        return Path(arg).resolve()
    cwd = Path.cwd()
    cand = cwd / "fdmap.config.json"
    return cand.resolve()


def cmd_scan(args: argparse.Namespace) -> int:
    config_path = _find_config(args.config)
    try:
        config = load_config(config_path)
    except ConfigError as e:
        _eprint(f"Config error: {e}")
        return 2

    # reachability check
    try:
        req = urllib.request.Request(config.base_url, method="GET", headers={"User-Agent": "fdmap/0.1"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            _ = resp.status
    except Exception as e:
        _eprint(f"Target not reachable: {config.base_url} ({e})")
        return 3

    try:
        result = run_scan(config, timeout_ms=args.timeout)
    except Exception as e:
        _eprint(f"Scan failed: {e}")
        return 4

    s = result["summary"]
    print(f"FD Map scan complete: {config.name}")
    print(f"  Captures: {s['ok']}/{s['totalCaptures']} ok, {s['failed']} failed")
    print(f"  Manifest: {result['manifestPath']}")
    print(f"  Report:   {result['reportPath']}")
    return 0 if s["failed"] == 0 else 5


def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True

    def check(name: str, passed: bool, detail: str) -> None:
        nonlocal ok
        mark = "OK" if passed else "FAIL"
        print(f"[{mark}] {name}: {detail}")
        if not passed:
            ok = False

    # Python
    check("Python", sys.version_info >= (3, 10), sys.version.split()[0])

    # Playwright package
    try:
        import playwright  # noqa: F401
        from importlib.metadata import version

        check("Playwright package", True, version("playwright"))
    except Exception as e:
        check("Playwright package", False, str(e))

    # Browser executable
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
        check("Chromium launch", True, "launched headless")
    except Exception as e:
        check("Chromium launch", False, str(e))

    # Config
    config_path = _find_config(args.config)
    if config_path.exists():
        try:
            config = load_config(config_path)
            check("Config", True, str(config_path))
            # reachability
            try:
                req = urllib.request.Request(config.base_url, method="GET", headers={"User-Agent": "fdmap/0.1"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    check("Target reachable", True, f"{config.base_url} ({resp.status})")
            except Exception as e:
                check("Target reachable", False, f"{config.base_url} ({e})")
            # output dir writable
            test = config.project_dir / ".fdmap-write-test"
            try:
                test.write_text("ok", encoding="utf-8")
                test.unlink()
                check("Output dir writable", True, str(config.project_dir))
            except Exception as e:
                check("Output dir writable", False, str(e))
        except ConfigError as e:
            check("Config", False, str(e))
    else:
        check("Config", False, f"not found at {config_path}")

    return 0 if ok else 1


class _FDMapHandler(SimpleHTTPRequestHandler):
    # directories injected
    dashboard_dir: Path
    project_dir: Path

    def translate_path(self, path: str) -> str:
        # serve /project/* from project_dir, else from dashboard_dir
        from urllib.parse import unquote, urlsplit

        raw = urlsplit(path).path
        raw = unquote(raw)
        if raw.startswith("/project/"):
            rel = raw[len("/project/") :]
            base = str(self.project_dir)
            return str((self.project_dir / rel).resolve())
        # default to dashboard
        rel = raw.lstrip("/")
        if not rel:
            rel = "index.html"
        full = (self.dashboard_dir / rel).resolve()
        # SPA fallback for non-asset routes
        if not full.exists() and "." not in Path(rel).name:
            return str((self.dashboard_dir / "index.html").resolve())
        return str(full)

    def log_message(self, fmt: str, *args: object) -> None:
        # quieter
        sys.stdout.write("[fdmap] " + (fmt % args) + "\n")

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def cmd_open(args: argparse.Namespace) -> int:
    config_path = _find_config(args.config)
    # project dir is config dir if config exists, else cwd
    if config_path.exists():
        try:
            config = load_config(config_path)
            project_dir = config.project_dir
        except ConfigError:
            project_dir = config_path.parent
    else:
        project_dir = Path.cwd().resolve()

    manifest = project_dir / "manifest.json"
    if not manifest.exists():
        _eprint(f"No scan found: {manifest}")
        _eprint("Run `fdmap scan` first.")
        return 2

    # locate dashboard dist
    # prefer packaged location relative to this file, then dev build in repo
    here = Path(__file__).resolve()
    candidates = [
        here.parent / "dashboard_dist",
        here.parents[2] / "dashboard" / "dist",
        Path.cwd() / "dashboard" / "dist",
    ]
    dashboard_dir = None
    for c in candidates:
        if (c / "index.html").exists():
            dashboard_dir = c
            break
    if dashboard_dir is None:
        _eprint("Dashboard build not found. Build the dashboard first (`npm run build` in dashboard/).")
        _eprint("Checked: " + ", ".join(str(c) for c in candidates))
        return 3

    port = args.port
    handler = type("H", (_FDMapHandler,), {"dashboard_dir": dashboard_dir, "project_dir": project_dir})
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as e:
        _eprint(f"Could not start server on port {port}: {e}")
        return 4

    url = f"http://127.0.0.1:{port}/?project=/project/manifest.json"
    print(f"FD Map dashboard: {url}")
    print(f"Project: {project_dir}")
    print("Press Ctrl+C to stop.")

    # open browser best-effort
    try:
        import webbrowser

        webbrowser.open(url)
    except Exception:
        pass

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fdmap", description="FD Map - visual frontend screen-mapping and inspection tool")
    sub = p.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Scan routes and capture screenshots")
    scan.add_argument("--config", "-c", help="Path to fdmap.config.json")
    scan.add_argument("--timeout", type=int, default=30000, help="Navigation timeout in ms (default: 30000)")
    scan.set_defaults(func=cmd_scan)

    op = sub.add_parser("open", help="Open the FD Map dashboard for a scanned project")
    op.add_argument("--config", "-c", help="Path to fdmap.config.json (to locate project dir)")
    op.add_argument("--port", "-p", type=int, default=4173, help="Dashboard port (default: 4173)")
    op.set_defaults(func=cmd_open)

    dr = sub.add_parser("doctor", help="Check environment and configuration")
    dr.add_argument("--config", "-c", help="Path to fdmap.config.json")
    dr.set_defaults(func=cmd_doctor)

    return p


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
