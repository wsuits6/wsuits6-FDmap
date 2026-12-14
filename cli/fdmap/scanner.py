import re
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from .config import ProjectConfig, RouteConfig, _name_from_path, _slugify
from .manifest import CaptureResult
from .routes_discovery import discover_routes_from_source

VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "mobile": {"width": 390, "height": 844},
}


def _safe_name(value: str) -> str:
    out = []
    for ch in value:
        if ch.isalnum() or ch in ("-", "_"):
            out.append(ch)
        else:
            out.append("-")
    s = "".join(out).strip("-")
    return s or "screen"


def _is_internal(href: str, base_url: str) -> bool:
    if not href:
        return False
    if href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return False
    parsed = urlparse(href)
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        return False
    base = urlparse(base_url)
    if parsed.netloc and parsed.netloc != base.netloc:
        return False
    return True


def _normalize_path(href: str, base_url: str) -> str | None:
    if not _is_internal(href, base_url):
        return None
    abs_url = urljoin(base_url.rstrip("/") + "/", href)
    parsed = urlparse(abs_url)
    base = urlparse(base_url)
    if parsed.netloc != base.netloc:
        return None
    path = parsed.path or "/"
    if not path.startswith("/"):
        path = "/" + path
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    # skip obvious static assets
    if re.search(r"\.(?:png|jpg|jpeg|gif|svg|webp|ico|pdf|zip|css|js|map|json|xml|txt|woff2?|ttf|eot)$", path, re.I):
        return None
    return path


def _collect_links(page, base_url: str) -> list[str]:
    hrefs = page.eval_on_selector_all(
        "a[href]",
        """els => els.map(e => e.getAttribute('href') || e.href || '')""",
    )
    paths: list[str] = []
    seen: set[str] = set()
    for href in hrefs:
        if not isinstance(href, str):
            continue
        p = _normalize_path(href, base_url)
        if p and p not in seen:
            seen.add(p)
            paths.append(p)
    return paths


def _is_excluded(path: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if not pat:
            continue
        if pat == path:
            return True
        if pat.endswith("*") and path.startswith(pat[:-1]):
            return True
        try:
            if re.search(pat, path):
                return True
        except re.error:
            if pat in path:
                return True
    return False


def _prepare_page(page, timeout_ms: int) -> None:
    # Avoid network-idle waits: analytics, polling, and streaming keep many apps busy.
    try:
        page.evaluate(
            """async () => {
                const sleep = (ms) => new Promise(r => setTimeout(r, ms));
                const maxSteps = 24;
                const step = Math.max(300, Math.floor(window.innerHeight * 0.8));
                let lastY = -1;
                for (let i = 0; i < maxSteps; i++) {
                    window.scrollBy(0, step);
                    await sleep(50);
                    const y = window.scrollY;
                    if (y === lastY) break;
                    lastY = y;
                    if (window.scrollY + window.innerHeight >= document.body.scrollHeight - 10) break;
                }
                window.scrollTo(0, 0);
                await sleep(100);
                const imgs = Array.from(document.images || []).slice(0, 20);
                await Promise.all(imgs.map(img => {
                    if (img.complete) return Promise.resolve();
                    return new Promise(res => { img.addEventListener('load', res, {once:true}); img.addEventListener('error', res, {once:true}); setTimeout(res, 400); });
                }));
                if (document.fonts && document.fonts.ready) { try { await Promise.race([document.fonts.ready, sleep(400)]); } catch(e) {} }
            }"""
        )
    except Exception:
        pass
    page.wait_for_timeout(150)


def scan_project(
    config: ProjectConfig,
    viewports: Iterable[str] | None = None,
    timeout_ms: int = 30000,
    storage_state: str | None = None,
) -> tuple[list[CaptureResult], list[dict[str, str]], dict[str, dict[str, int]], list[RouteConfig]]:
    selected = list(viewports) if viewports else list(VIEWPORTS.keys())
    for vp in selected:
        if vp not in VIEWPORTS:
            raise ValueError(f"Unknown viewport: {vp}")

    results: list[CaptureResult] = []
    discovered_connections: list[dict[str, str]] = []

    # seed routes
    routes: list[RouteConfig] = []
    seen_paths: set[str] = set()
    seen_ids: set[str] = set()

    def add_route(path: str, name: str | None = None, rid: str | None = None) -> RouteConfig | None:
        if config.max_pages is not None and len(routes) >= config.max_pages:
            return None
        if not path.startswith("/"):
            return None
        if len(path) > 1 and path.endswith("/"):
            path = path[:-1]
        if path in seen_paths or _is_excluded(path, config.exclude):
            return None
        base_id = rid or _slugify(path)
        final_id = base_id
        n = 2
        while final_id in seen_ids:
            final_id = f"{base_id}-{n}"
            n += 1
        route = RouteConfig(id=final_id, path=path, name=name or _name_from_path(path))
        routes.append(route)
        seen_paths.add(path)
        seen_ids.add(final_id)
        return route

    for r in config.routes:
        add_route(r.path, r.name, r.id)
    # augment with local source route discovery (helps big apps / SPAs)
    remaining = None if config.max_pages is None else max(0, config.max_pages - len(routes))
    if remaining != 0:
        for r in discover_routes_from_source(config.project_dir, limit=remaining):
            add_route(r.path, r.name, r.id)
    if not routes:
        add_route("/", "Home", "home")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            # discovery pass (desktop context)
            discovered_link_map: dict[str, list[str]] = {}
            if config.discover:
                context = browser.new_context(
                    viewport={"width": VIEWPORTS["desktop"]["width"], "height": VIEWPORTS["desktop"]["height"]},
                    storage_state=storage_state,
                )
                page = context.new_page()
                page.set_default_timeout(timeout_ms)
                i = 0
                while i < len(routes):
                    route = routes[i]
                    url = config.resolve_url(route.path)
                    try:
                        page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                        _prepare_page(page, timeout_ms)
                        links = _collect_links(page, config.base_url)
                        discovered_link_map[route.id] = links
                        for lp in links:
                            if config.max_pages is not None and len(routes) >= config.max_pages:
                                break
                            add_route(lp)
                    except Exception:
                        discovered_link_map.setdefault(route.id, [])
                    i += 1
                context.close()
            else:
                # still collect links for configured routes during first capture pass
                pass

            # capture passes
            route_path_map = {r.path: r.id for r in routes}
            total = len(routes) * len(selected)
            done = 0
            for vp_name in selected:
                vp = VIEWPORTS[vp_name]
                context = browser.new_context(
                    viewport={"width": vp["width"], "height": vp["height"]},
                    storage_state=storage_state,
                )
                page = context.new_page()
                page.set_default_timeout(timeout_ms)
                for route in routes:
                    done += 1
                    print(f"[fdmap] ({done}/{total}) {vp_name} {route.path}")
                    url = config.resolve_url(route.path)
                    shot_rel = f"captures/{vp_name}/{_safe_name(route.id)}.png"
                    shot_path = config.project_dir / shot_rel
                    shot_path.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        response = page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                        _prepare_page(page, timeout_ms)
                        title = page.title()
                        status_code = response.status if response else None
                        http_error = None
                        if response is None:
                            http_error = "No response received"
                        elif status_code is not None and status_code >= 400:
                            http_error = f"HTTP {status_code}"

                        # avoid huge blank captures: ensure body has some content
                        try:
                            content_height = page.evaluate("() => Math.max(document.body?.scrollHeight||0, document.documentElement?.scrollHeight||0)")
                        except Exception:
                            content_height = 0

                        page.screenshot(path=str(shot_path), full_page=True, timeout=timeout_ms, animations="disabled")

                        err = http_error
                        if not err and isinstance(content_height, (int, float)) and content_height < 20:
                            err = "Page rendered with no visible content"

                        results.append(
                            CaptureResult(
                                route_id=route.id,
                                route_name=route.name,
                                path=route.path,
                                url=url,
                                viewport=vp_name,
                                status="failed" if err else "ok",
                                screenshot=shot_rel,
                                error=err,
                                title=title,
                            )
                        )

                        # collect links on first viewport if discovery was off
                        if (not config.discover) and vp_name == selected[0]:
                            try:
                                links = _collect_links(page, config.base_url)
                            except Exception:
                                links = []
                            discovered_link_map[route.id] = links
                    except PlaywrightTimeoutError as e:
                        results.append(
                            CaptureResult(
                                route_id=route.id,
                                route_name=route.name,
                                path=route.path,
                                url=url,
                                viewport=vp_name,
                                status="failed",
                                screenshot=None,
                                error=f"Navigation timeout: {e}",
                            )
                        )
                    except Exception as e:
                        results.append(
                            CaptureResult(
                                route_id=route.id,
                                route_name=route.name,
                                path=route.path,
                                url=url,
                                viewport=vp_name,
                                status="failed",
                                screenshot=None,
                                error=str(e),
                            )
                        )
                context.close()

            # build discovered connections
            for from_id, links in discovered_link_map.items():
                for link_path in links:
                    target_id = route_path_map.get(link_path)
                    if target_id and target_id != from_id:
                        discovered_connections.append({"from": from_id, "to": target_id, "label": link_path})
        finally:
            browser.close()

    vp_meta = {name: VIEWPORTS[name] for name in selected}
    return results, discovered_connections, vp_meta, routes
