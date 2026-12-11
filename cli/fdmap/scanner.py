from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from .config import ProjectConfig
from .manifest import CaptureResult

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
    if href.startswith(("#", "mailto:", "tel:", "javascript:")):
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
    return path


def _collect_links(page, base_url: str) -> list[str]:
    hrefs = page.eval_on_selector_all(
        "a[href]",
        "els => els.map(e => e.getAttribute('href'))",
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


def scan_project(
    config: ProjectConfig,
    viewports: Iterable[str] | None = None,
    timeout_ms: int = 30000,
) -> tuple[list[CaptureResult], list[dict[str, str]], dict[str, dict[str, int]]]:
    selected = list(viewports) if viewports else list(VIEWPORTS.keys())
    for vp in selected:
        if vp not in VIEWPORTS:
            raise ValueError(f"Unknown viewport: {vp}")

    results: list[CaptureResult] = []
    discovered_connections: list[dict[str, str]] = []
    route_path_map = {r.path: r.id for r in config.routes}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            for vp_name in selected:
                vp = VIEWPORTS[vp_name]
                context = browser.new_context(viewport={"width": vp["width"], "height": vp["height"]})
                page = context.new_page()
                page.set_default_timeout(timeout_ms)
                for route in config.routes:
                    url = config.resolve_url(route.path)
                    shot_rel = f"captures/{vp_name}/{_safe_name(route.id)}.png"
                    shot_path = config.project_dir / shot_rel
                    shot_path.parent.mkdir(parents=True, exist_ok=True)
                    try:
                        response = page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                        page.wait_for_timeout(250)
                        title = page.title()
                        status_code = response.status if response else None
                        http_error = None
                        if response is None:
                            http_error = "No response received"
                        elif status_code is not None and status_code >= 400:
                            http_error = f"HTTP {status_code}"
                        page.screenshot(path=str(shot_path), full_page=True)
                        if http_error:
                            results.append(
                                CaptureResult(
                                    route_id=route.id,
                                    route_name=route.name,
                                    path=route.path,
                                    url=url,
                                    viewport=vp_name,
                                    status="failed",
                                    screenshot=shot_rel,
                                    error=http_error,
                                    title=title,
                                )
                            )
                        else:
                            results.append(
                                CaptureResult(
                                    route_id=route.id,
                                    route_name=route.name,
                                    path=route.path,
                                    url=url,
                                    viewport=vp_name,
                                    status="ok",
                                    screenshot=shot_rel,
                                    title=title,
                                )
                            )
                        # collect links only on first viewport pass
                        if vp_name == selected[0]:
                            for link_path in _collect_links(page, config.base_url):
                                target_id = route_path_map.get(link_path)
                                if target_id and target_id != route.id:
                                    discovered_connections.append(
                                        {"from": route.id, "to": target_id, "label": link_path}
                                    )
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
        finally:
            browser.close()

    vp_meta = {name: VIEWPORTS[name] for name in selected}
    return results, discovered_connections, vp_meta
