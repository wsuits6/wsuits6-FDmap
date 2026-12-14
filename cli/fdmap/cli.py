import argparse
import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse, urlsplit, urlunsplit

from .config import ConfigError, ProjectConfig, load_config, make_default_config, write_default_config
from .scan_runner import run_scan


def _print_banner() -> None:
    blue = "\033[1;34m" if sys.stdout.isatty() else ""
    cyan = "\033[1;36m" if sys.stdout.isatty() else ""
    reset = "\033[0m" if sys.stdout.isatty() else ""
    print(f"{cyan}+---------------------------------------------+{reset}")
    print(f"{blue}|  FD MAP  |  FRONTEND SCREEN MAPPER           |{reset}")
    print(f"{cyan}+---------------------------------------------+{reset}")


def _eprint(msg: str) -> None:
    print(msg, file=sys.stderr)


def _is_url(value: str) -> bool:
    return value.startswith("http://") or value.startswith("https://")


def _find_config(arg: str | None) -> Path | None:
    if arg:
        p = Path(arg).resolve()
        return p
    cwd = Path.cwd()
    for name in ("fdmap.config.json", ".fdmap/fdmap.config.json"):
        cand = cwd / name
        if cand.exists():
            return cand.resolve()
    return None


def _detect_dev_url(project_dir: Path) -> str:
    pkg = project_dir / "package.json"
    port = 5173
    if pkg.exists():
        try:
            import json as _json
            data = _json.loads(pkg.read_text(encoding="utf-8"))
            scripts = data.get("scripts", {}) if isinstance(data, dict) else {}
            dev = str(scripts.get("dev") or scripts.get("start") or "")
            m = __import__("re").search(r"--port[=\s]+(\d{2,5})", dev)
            if m:
                port = int(m.group(1))
            elif "vite" in dev:
                port = 5173
            elif "next" in dev or "nuxt" in dev:
                port = 3000
            elif not dev and (project_dir / "index.html").exists():
                port = 8000
        except Exception:
            pass
    elif (project_dir / "index.html").exists():
        port = 8000
    return f"http://localhost:{port}"


def _detect_dev_command(project_dir: Path, port: int | None = None) -> list[str] | None:
    pkg = project_dir / "package.json"
    if not pkg.exists():
        if (project_dir / "index.html").exists():
            return [sys.executable, "-m", "http.server", str(port or 8000), "--bind", "127.0.0.1"]
        return None
    try:
        data = json.loads(pkg.read_text(encoding="utf-8"))
        scripts = data.get("scripts", {}) if isinstance(data, dict) else {}
        if not isinstance(scripts, dict):
            if (project_dir / "index.html").exists():
                return [sys.executable, "-m", "http.server", str(port or 8000), "--bind", "127.0.0.1"]
            return None
        script = "dev" if scripts.get("dev") else "start" if scripts.get("start") else None
        if script is None:
            if (project_dir / "index.html").exists():
                return [sys.executable, "-m", "http.server", str(port or 8000), "--bind", "127.0.0.1"]
            return None
    except (OSError, json.JSONDecodeError):
        return None

    if (project_dir / "pnpm-lock.yaml").exists():
        manager = "pnpm"
        command = [manager, "run", script]
    elif (project_dir / "yarn.lock").exists():
        manager = "yarn"
        command = [manager, "run", script]
    elif (project_dir / "bun.lockb").exists() or (project_dir / "bun.lock").exists():
        manager = "bun"
        command = [manager, "run", script]
    else:
        manager = "npm"
        command = [manager, "run", script]
    if port is not None:
        command.extend(["--", "--port", str(port)] if manager in ("npm", "pnpm") else ["--port", str(port)])
    return command if shutil.which(manager) else None


def _is_local_url(url: str) -> bool:
    return urlsplit(url).hostname in ("localhost", "127.0.0.1", "::1")


def _port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _find_available_port(start: int) -> int:
    for port in range(start, 65536):
        if _port_available(port):
            return port
    raise OSError(f"No available TCP ports at or above {start}")


def _url_with_port(url: str, port: int) -> str:
    parsed = urlsplit(url)
    host = parsed.hostname or "localhost"
    if ":" in host:
        host = f"[{host}]"
    netloc = f"{host}:{port}"
    return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))


def _target_reachable(base_url: str) -> bool:
    req = urllib.request.Request(base_url, method="GET", headers={"User-Agent": "fdmap/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=2):
            return True
    except HTTPError:
        # An auth or application error still proves a server is listening.
        return True
    except (URLError, OSError, TimeoutError):
        return False


def _stop_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _ensure_target_running(config: ProjectConfig, args: argparse.Namespace) -> subprocess.Popen[bytes] | None:
    no_start = getattr(args, "no_start", False)
    command_text = getattr(args, "start_command", None)
    launch_port: int | None = None

    if not no_start and not command_text and not getattr(args, "target", None) and _is_local_url(config.base_url):
        detected_command = _detect_dev_command(config.project_dir)
        if detected_command is not None:
            parsed_url = urlsplit(config.base_url)
            default_port = parsed_url.port or (443 if parsed_url.scheme == "https" else 80)
            try:
                launch_port = _find_available_port(default_port)
            except OSError as e:
                _eprint(f"Cannot start frontend: {e}")
                return None
            if launch_port != default_port:
                print(f"Port {default_port} is busy; starting frontend on {launch_port}.")
            config.base_url = _url_with_port(config.base_url, launch_port)
            command = _detect_dev_command(config.project_dir, port=launch_port)
        else:
            command = None
    else:
        command = None

    if command is None and _target_reachable(config.base_url):
        print(f"Frontend URL: {config.base_url} (already running)")
        return None

    if no_start:
        _eprint(f"Target not reachable: {config.base_url}")
        _eprint("Start the frontend or omit --no-start to let fdmap start its dev script.")
        return None

    if command_text:
        try:
            command = shlex.split(command_text)
        except ValueError as e:
            _eprint(f"Invalid --start-command: {e}")
            return None
        if not command:
            _eprint("--start-command cannot be empty.")
            return None
    elif command is None:
        command = _detect_dev_command(config.project_dir)
        if command is None:
            _eprint(f"Target not reachable: {config.base_url}")
            _eprint("Start the frontend, or pass --start-command (or use --no-start to disable auto-start).")
            return None

    if not shutil.which(command[0]):
        _eprint(f"Cannot start frontend: command not found: {command[0]}")
        return None

    log_path = config.project_dir / ".fdmap" / "dev-server.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Starting frontend in background: {' '.join(command)}")
    print(f"Frontend output: {log_path}")
    try:
        with log_path.open("ab") as log_file:
            process = subprocess.Popen(
                command,
                cwd=config.project_dir,
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                env={**os.environ, "PORT": str(launch_port)} if launch_port is not None else None,
            )
    except OSError as e:
        _eprint(f"Could not start frontend: {e}")
        return None

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if process.poll() is not None:
            _eprint("Frontend dev command exited before the target became reachable.")
            return None
        if _target_reachable(config.base_url):
            print(f"Frontend URL: {config.base_url}")
            return process
        time.sleep(0.25)

    _eprint(f"Frontend did not become reachable within 30 seconds: {config.base_url}")
    _stop_process(process)
    return None


def _load_or_create_config(target: str | None, max_pages: int | None = None) -> tuple[object, Path]:
    # target can be: None, config path, or URL
    if target and _is_url(target):
        cfg_path = Path.cwd() / "fdmap.config.json"
        if cfg_path.exists():
            config = load_config(cfg_path)
            config.base_url = target.rstrip("/")
            if max_pages is not None:
                config.max_pages = max_pages
            return config, cfg_path
        config = make_default_config(target, name=_name_from_url(target))
        if max_pages is not None:
            config.max_pages = max_pages
        config.config_path = cfg_path
        write_default_config(config, cfg_path)
        print(f"Created config: {cfg_path}")
        return config, cfg_path

    cfg_path = _find_config(target)
    if cfg_path is None:
        # no config: if inside a frontend-like project, make a sensible default
        pkg = Path.cwd() / "package.json"
        if pkg.exists() or (Path.cwd() / "index.html").exists():
            cfg_path = (Path.cwd() / "fdmap.config.json").resolve()
            base = _detect_dev_url(Path.cwd())
            config = make_default_config(base, name=Path.cwd().name.replace('-', ' ').replace('_', ' ').title())
            config.max_pages = max_pages
            config.config_path = cfg_path
            write_default_config(config, cfg_path)
            print(f"Created config: {cfg_path}")
            print(f"Using detected dev URL: {base} (edit fdmap.config.json if different)")
            return config, cfg_path
        raise ConfigError("No fdmap.config.json found. Run: fdmap scan <url>")
    config = load_config(cfg_path)
    if max_pages is not None:
        config.max_pages = max_pages
    return config, cfg_path


def _name_from_url(url: str) -> str:
    try:
        host = urlparse(url).hostname or "Frontend App"
        host = host.replace("www.", "")
        if host in ("localhost", "127.0.0.1", "0.0.0.0"):
            return "Local Frontend"
        part = host.split(".")[0].replace("-", " ").replace("_", " ").strip()
        return part.title() or "Frontend App"
    except Exception:
        return "Frontend App"


def cmd_scan(args: argparse.Namespace) -> int:
    _print_banner()
    try:
        config, _ = _load_or_create_config(args.target, max_pages=args.max_pages)
    except ConfigError as e:
        _eprint(f"Config error: {e}")
        return 2

    if args.no_discover:
        config.discover = False

    storage_state = getattr(args, "storage_state", None)
    if storage_state:
        state_path = Path(storage_state).expanduser().resolve()
        if not state_path.is_file():
            _eprint(f"Storage state file not found: {state_path}")
            return 2
        storage_state = str(state_path)

    viewports = ["desktop"] if args.desktop_only else None
    process = _ensure_target_running(config, args)
    if process is None and not _target_reachable(config.base_url):
        return 3
    try:
        try:
            result = run_scan(config, viewports=viewports, timeout_ms=args.timeout, storage_state=storage_state)
        except Exception as e:
            _eprint(f"Scan failed: {e}")
            return 4

        s = result["summary"]
        print(f"FD Map scan complete: {config.name}")
        print(f"  Routes:   {s['routes']}")
        print(f"  Captures: {s['ok']}/{s['totalCaptures']} ok, {s['failed']} failed")
        print(f"  Manifest: {result['manifestPath']}")
        print(f"  Report:   {result['reportPath']}")
        scan_code = 0 if s["failed"] == 0 else 5
        if not getattr(args, "no_open", False):
            run_args = argparse.Namespace(
                target=str(config.config_path),
                port=getattr(args, "dashboard_port", 4173),
                managed_frontend=process is not None,
            )
            dashboard_code = cmd_run(run_args)
            if dashboard_code != 0:
                return dashboard_code
        return scan_code
    finally:
        if process is not None:
            _stop_process(process)



class _FDMapHandler(SimpleHTTPRequestHandler):
    dashboard_dir: Path
    project_dir: Path

    def translate_path(self, path: str) -> str:
        from urllib.parse import unquote, urlsplit

        raw = unquote(urlsplit(path).path)
        if raw.startswith("/project/"):
            rel = raw[len("/project/") :]
            return str((self.project_dir / rel).resolve())
        rel = raw.lstrip("/") or "index.html"
        full = (self.dashboard_dir / rel).resolve()
        if not full.exists() and "." not in Path(rel).name:
            return str((self.dashboard_dir / "index.html").resolve())
        return str(full)

    def log_message(self, fmt: str, *args: object) -> None:
        sys.stdout.write("[fdmap] " + (fmt % args) + "\n")

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def _resolve_project_dir(target: str | None) -> Path:
    # target can be config path, project dir, or None
    if target and not _is_url(target):
        p = Path(target).resolve()
        if p.is_dir():
            if (p / "manifest.json").exists():
                return p
            if (p / "fdmap.config.json").exists():
                return p
        if p.is_file():
            return p.parent
    cfg = _find_config(target)
    if cfg and cfg.exists():
        return cfg.parent
    # fallback: cwd if manifest exists
    cwd = Path.cwd().resolve()
    if (cwd / "manifest.json").exists():
        return cwd
    return cwd


def cmd_run(args: argparse.Namespace) -> int:
    project_dir = _resolve_project_dir(args.target)
    manifest = project_dir / "manifest.json"
    if not manifest.exists():
        # convenience: if config exists but no manifest, run scan first
        cfg = _find_config(args.target)
        if cfg and cfg.exists():
            print("No manifest found. Running scan first...")
            scan_args = argparse.Namespace(
                target=str(cfg),
                timeout=15000,
                max_pages=None,
                no_discover=False,
                desktop_only=False,
                storage_state=None,
                start_command=None,
                no_start=False,
                no_open=True,
                dashboard_port=args.port,
            )
            code = cmd_scan(scan_args)
            if code not in (0, 5):
                return code
        if not manifest.exists():
            _eprint(f"No scan found: {manifest}")
            _eprint("Run: fdmap scan <url>")
            return 2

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
        _eprint("Dashboard build not found. Reinstall FD Map or run `npm run build` in dashboard/.")
        return 3

    port = args.port
    handler = type("H", (_FDMapHandler,), {"dashboard_dir": dashboard_dir, "project_dir": project_dir})
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    except OSError as e:
        _eprint(f"Could not start server on port {port}: {e}")
        return 4

    url = f"http://127.0.0.1:{port}/?project=/project/manifest.json"
    print(f"FD Map: {url}")
    if getattr(args, "managed_frontend", False):
        print("Press Ctrl+C to stop the map and the frontend server started by this scan.")
    else:
        print("Press Ctrl+C to stop.")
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


def cmd_doctor(args: argparse.Namespace) -> int:
    ok = True
    def check(name: str, passed: bool, detail: str) -> None:
        nonlocal ok
        mark = "OK" if passed else "FAIL"
        print(f"[{mark}] {name}: {detail}")
        if not passed:
            ok = False

    check("Python", sys.version_info >= (3, 10), sys.version.split()[0])
    try:
        from importlib.metadata import version
        check("Playwright package", True, version("playwright"))
    except Exception as e:
        check("Playwright package", False, str(e))
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            browser.close()
        check("Chromium launch", True, "launched headless")
    except Exception as e:
        check("Chromium launch", False, str(e))

    cfg_path = _find_config(args.target)
    if cfg_path and cfg_path.exists():
        try:
            config = load_config(cfg_path)
            check("Config", True, str(cfg_path))
            try:
                req = urllib.request.Request(config.base_url, method="GET", headers={"User-Agent": "fdmap/0.1"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    check("Target reachable", True, f"{config.base_url} ({resp.status})")
            except Exception as e:
                check("Target reachable", False, f"{config.base_url} ({e})")
        except ConfigError as e:
            check("Config", False, str(e))
    else:
        check("Config", True, "not required (pass URL to `fdmap scan <url>`)")
    return 0 if ok else 1


def _latest_release_tag(tags: list[str]) -> str | None:
    releases: list[tuple[tuple[int, int, int], str]] = []
    for tag in tags:
        match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", tag)
        if match:
            releases.append(((int(match[1]), int(match[2]), int(match[3])), tag))
    return max(releases)[1] if releases else None


def cmd_update(_args: argparse.Namespace) -> int:
    repo_dir = Path(__file__).resolve().parents[2]

    def git(*command: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(repo_dir), *command],
            check=False,
            capture_output=True,
            text=True,
        )

    if not (repo_dir / ".git").exists():
        _eprint("This FD Map installation has no Git checkout to update.")
        return 2
    status = git("status", "--porcelain", "--untracked-files=no")
    if status.returncode != 0:
        _eprint(f"Could not inspect the FD Map checkout: {status.stderr.strip()}")
        return 2
    if status.stdout.strip():
        _eprint("FD Map has local tracked changes. Commit or stash them before updating.")
        return 2

    fetched = git("fetch", "--tags", "origin")
    if fetched.returncode != 0:
        _eprint(f"Could not fetch release tags: {fetched.stderr.strip()}")
        return 3

    tags = git("tag", "--list")
    if tags.returncode != 0:
        _eprint(f"Could not list release tags: {tags.stderr.strip()}")
        return 3
    latest = _latest_release_tag(tags.stdout.splitlines())
    if latest is None:
        _eprint("No stable version tags found. FD Map updates are published as vMAJOR.MINOR.PATCH tags.")
        return 3

    target_revision = git("rev-parse", f"{latest}^{{commit}}")
    current_revision = git("rev-parse", "HEAD")
    if target_revision.returncode != 0 or current_revision.returncode != 0:
        _eprint("Could not compare the installed version with the latest release.")
        return 3
    if target_revision.stdout.strip() == current_revision.stdout.strip():
        print(f"FD Map is already up to date ({latest}).")
        return 0

    print(f"Updating FD Map to {latest}...")
    checkout = git("checkout", "--detach", latest)
    if checkout.returncode != 0:
        _eprint(f"Could not switch to {latest}: {checkout.stderr.strip()}")
        return 4

    installer = repo_dir / "install.sh"
    installed = subprocess.run(["bash", str(installer)], cwd=repo_dir, check=False)
    if installed.returncode != 0:
        _eprint(f"FD Map source is at {latest}, but reinstall failed with exit code {installed.returncode}.")
        return installed.returncode
    print(f"FD Map updated to {latest}.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fdmap", description="FD Map - visual frontend screen-mapping and inspection tool")
    sub = p.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Scan a frontend and capture screens (creates config if needed)")
    scan.add_argument("target", nargs="?", help="Frontend URL (e.g. http://localhost:5173) or config path")
    scan.add_argument("--config", "-c", dest="target", help=argparse.SUPPRESS)
    scan.add_argument("--timeout", type=_positive_int, default=15000, help="Navigation timeout in ms (default: 15000)")
    scan.add_argument("--max-pages", type=_positive_int, default=None, help="Maximum routes to capture (default: all discovered routes)")
    scan.add_argument("--desktop-only", action="store_true", help="Capture desktop only (faster)")
    scan.add_argument("--no-discover", action="store_true", help="Only capture routes listed in config")
    scan.add_argument("--storage-state", help="Playwright storage-state JSON for authenticated routes")
    scan.add_argument("--start-command", help="Command to start the frontend if it is not reachable")
    scan.add_argument("--no-start", action="store_true", help="Do not start a frontend dev server automatically")
    scan.add_argument("--no-open", action="store_true", help="Do not open the dashboard after scanning")
    scan.add_argument("--dashboard-port", type=int, default=4173, help="Dashboard port when opened automatically")
    scan.set_defaults(func=cmd_scan)

    run = sub.add_parser("run", help="Open the FD Map dashboard")
    run.add_argument("target", nargs="?", help="Project dir or config path (optional)")
    run.add_argument("--config", "-c", dest="target", help=argparse.SUPPRESS)
    run.add_argument("--port", "-p", type=int, default=4173, help="Dashboard port (default: 4173)")
    run.set_defaults(func=cmd_run)

    # alias
    op = sub.add_parser("open", help="Alias for run")
    op.add_argument("target", nargs="?", help="Project dir or config path (optional)")
    op.add_argument("--config", "-c", dest="target", help=argparse.SUPPRESS)
    op.add_argument("--port", "-p", type=int, default=4173, help="Dashboard port (default: 4173)")
    op.set_defaults(func=cmd_run)

    dr = sub.add_parser("doctor", help="Check environment")
    dr.add_argument("target", nargs="?", help="Config path (optional)")
    dr.add_argument("--config", "-c", dest="target", help=argparse.SUPPRESS)
    dr.set_defaults(func=cmd_doctor)

    update = sub.add_parser("update", help="Update FD Map to the latest stable tagged release")
    update.set_defaults(func=cmd_update)

    return p


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError("must be a positive integer") from e
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    arguments = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(arguments or ["scan"])
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
