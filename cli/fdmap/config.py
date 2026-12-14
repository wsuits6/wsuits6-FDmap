import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urljoin


class ConfigError(ValueError):
    pass


@dataclass
class RouteConfig:
    id: str
    path: str
    name: str


@dataclass
class ConnectionConfig:
    from_id: str
    to_id: str
    label: str = ""


@dataclass
class ProjectConfig:
    name: str
    base_url: str
    routes: list[RouteConfig] = field(default_factory=list)
    connections: list[ConnectionConfig] = field(default_factory=list)
    config_path: Path = field(default_factory=lambda: Path("fdmap.config.json"))
    discover: bool = True
    max_pages: int | None = None
    same_origin_only: bool = True
    exclude: list[str] = field(default_factory=list)

    @property
    def project_dir(self) -> Path:
        config_dir = self.config_path.parent.resolve()
        return config_dir.parent if config_dir.name == ".fdmap" else config_dir

    def resolve_url(self, path: str) -> str:
        base = self.base_url.rstrip("/") + "/"
        rel = path.lstrip("/")
        return urljoin(base, rel)


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise ConfigError(msg)


def _load_json(path: Path) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as e:
        raise ConfigError(f"Config not found: {path}") from e
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ConfigError(f"Invalid JSON in {path}: {e}") from e
    _require(isinstance(data, dict), "Config root must be an object")
    return data


def _slugify(path: str) -> str:
    p = path.strip("/") or "home"
    p = re.sub(r"[^a-zA-Z0-9]+", "-", p).strip("-").lower()
    return p or "home"


def _name_from_path(path: str) -> str:
    if path == "/":
        return "Home"
    parts = [p for p in path.strip("/").split("/") if p]
    name = parts[-1]
    name = re.sub(r"[-_]+", " ", name).strip()
    name = re.sub(r"\b\w", lambda m: m.group(0).upper(), name)
    return name or "Page"


def load_config(path: str | Path) -> ProjectConfig:
    config_path = Path(path).resolve()
    data = _load_json(config_path)

    name = data.get("name") or "Frontend App"
    base_url = data.get("baseUrl")
    routes_raw = data.get("routes", [])
    connections_raw = data.get("connections", [])
    discover = data.get("discover", True)
    max_pages = data.get("maxPages")
    same_origin_only = data.get("sameOriginOnly", True)
    exclude = data.get("exclude", [])

    _require(isinstance(name, str) and name.strip(), "Config 'name' must be a non-empty string")
    _require(isinstance(base_url, str) and base_url.strip(), "Config 'baseUrl' must be a non-empty string")
    _require(base_url.startswith("http://") or base_url.startswith("https://"), "Config 'baseUrl' must start with http:// or https://")
    _require(isinstance(routes_raw, list), "Config 'routes' must be an array")
    _require(isinstance(discover, bool), "Config 'discover' must be boolean")
    _require(max_pages is None or (isinstance(max_pages, int) and not isinstance(max_pages, bool) and max_pages > 0), "Config 'maxPages' must be a positive integer or null")
    _require(isinstance(same_origin_only, bool), "Config 'sameOriginOnly' must be boolean")
    _require(isinstance(exclude, list) and all(isinstance(x, str) for x in exclude), "Config 'exclude' must be an array of strings")

    routes: list[RouteConfig] = []
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    for i, item in enumerate(routes_raw):
        _require(isinstance(item, dict), f"Route at index {i} must be an object")
        rid = item.get("id") or _slugify(str(item.get("path", "/")))
        rpath = item.get("path")
        rname = item.get("name") or _name_from_path(str(rpath or "/"))
        _require(isinstance(rid, str) and rid.strip(), f"Route at index {i} has invalid 'id'")
        _require(rid not in seen_ids, f"Duplicate route id: {rid}")
        _require(isinstance(rpath, str) and rpath.startswith("/"), f"Route '{rid}' path must start with '/'")
        _require(isinstance(rname, str) and rname.strip(), f"Route '{rid}' has invalid 'name'")
        if rpath in seen_paths:
            continue
        seen_ids.add(rid)
        seen_paths.add(rpath)
        routes.append(RouteConfig(id=rid, path=rpath, name=rname))

    connections: list[ConnectionConfig] = []
    _require(isinstance(connections_raw, list), "Config 'connections' must be an array when provided")
    known = {r.id for r in routes}
    for i, item in enumerate(connections_raw):
        _require(isinstance(item, dict), f"Connection at index {i} must be an object")
        from_id = item.get("from")
        to_id = item.get("to")
        label = item.get("label", "")
        _require(isinstance(from_id, str) and (not known or from_id in known), f"Connection at index {i} has unknown 'from' route")
        _require(isinstance(to_id, str) and (not known or to_id in known), f"Connection at index {i} has unknown 'to' route")
        _require(isinstance(label, str), f"Connection at index {i} has invalid 'label'")
        connections.append(ConnectionConfig(from_id=from_id, to_id=to_id, label=label))

    return ProjectConfig(
        name=name.strip(),
        base_url=base_url.strip(),
        routes=routes,
        connections=connections,
        config_path=config_path,
        discover=discover,
        max_pages=max_pages,
        same_origin_only=same_origin_only,
        exclude=exclude,
    )


def make_default_config(base_url: str, name: str = "Frontend App") -> ProjectConfig:
    base = base_url.strip()
    if not (base.startswith("http://") or base.startswith("https://")):
        raise ConfigError("baseUrl must start with http:// or https://")
    return ProjectConfig(
        name=name,
        base_url=base,
        routes=[RouteConfig(id="home", path="/", name="Home")],
        connections=[],
        config_path=Path.cwd() / "fdmap.config.json",
        discover=True,
        max_pages=None,
        same_origin_only=True,
        exclude=[],
    )


def write_default_config(config: ProjectConfig, path: Path) -> None:
    data = {
        "name": config.name,
        "baseUrl": config.base_url,
        "discover": config.discover,
        "maxPages": config.max_pages,
        "sameOriginOnly": config.same_origin_only,
        "exclude": config.exclude,
        "routes": [{"id": r.id, "path": r.path, "name": r.name} for r in config.routes],
        "connections": [{"from": c.from_id, "to": c.to_id, "label": c.label} for c in config.connections],
    }
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
