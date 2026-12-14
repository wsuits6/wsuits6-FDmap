from typing import Any

from .config import ProjectConfig
from .manifest import Manifest, ScreenEntry, now_iso, write_json
from .scanner import scan_project


def _merge_connections(
    config_connections: list[Any],
    discovered: list[dict[str, str]],
) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    seen: set[tuple[str, str, str]] = set()

    for c in config_connections:
        key = (c.from_id, c.to_id, c.label or "")
        if key in seen:
            continue
        seen.add(key)
        merged.append({"from": c.from_id, "to": c.to_id, "label": c.label or ""})

    for c in discovered:
        key = (c["from"], c["to"], c.get("label", ""))
        # skip if same edge exists (any label) from config to reduce noise
        if any((c["from"], c["to"]) == (m["from"], m["to"]) for m in merged):
            continue
        if key in seen:
            continue
        seen.add(key)
        merged.append({"from": c["from"], "to": c["to"], "label": c.get("label", "")})

    return merged


def run_scan(
    config: ProjectConfig,
    viewports: list[str] | None = None,
    timeout_ms: int = 30000,
    storage_state: str | None = None,
) -> dict[str, Any]:
    results, discovered, vp_meta, routes = scan_project(
        config, viewports=viewports, timeout_ms=timeout_ms, storage_state=storage_state
    )

    screens: list[ScreenEntry] = []
    for r in results:
        screens.append(
            ScreenEntry(
                id=f"{r.route_id}__{r.viewport}",
                routeId=r.route_id,
                name=r.route_name,
                path=r.path,
                url=r.url,
                viewport=r.viewport,
                status=r.status,
                screenshot=r.screenshot,
                error=r.error,
                title=r.title,
            )
        )

    connections = _merge_connections(config.connections, discovered)
    manifest = Manifest(
        name=config.name,
        baseUrl=config.base_url,
        generatedAt=now_iso(),
        viewports=vp_meta,
        screens=screens,
        connections=connections,
    )

    out_manifest = config.project_dir / "manifest.json"
    write_json(out_manifest, manifest.to_dict())

    ok = sum(1 for r in results if r.status == "ok")
    failed = sum(1 for r in results if r.status == "failed")
    report = {
        "name": config.name,
        "baseUrl": config.base_url,
        "generatedAt": manifest.generatedAt,
        "config": str(config.config_path),
        "summary": {
            "totalCaptures": len(results),
            "ok": ok,
            "failed": failed,
            "routes": len(routes),
            "viewports": list(vp_meta.keys()),
        },
        "captures": [r.__dict__ for r in results],
        "connections": connections,
        "routes": [{"id": r.id, "path": r.path, "name": r.name} for r in routes],
    }
    out_report = config.project_dir / "reports" / "scan-report.json"
    write_json(out_report, report)

    return {
        "manifestPath": str(out_manifest),
        "reportPath": str(out_report),
        "summary": report["summary"],
    }
