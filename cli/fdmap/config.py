import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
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

    @property
    def project_dir(self) -> Path:
        return self.config_path.parent.resolve()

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


def load_config(path: str | Path) -> ProjectConfig:
    config_path = Path(path).resolve()
    data = _load_json(config_path)

    name = data.get("name")
    base_url = data.get("baseUrl")
    routes_raw = data.get("routes")
    connections_raw = data.get("connections", [])

    _require(isinstance(name, str) and name.strip(), "Config 'name' must be a non-empty string")
    _require(isinstance(base_url, str) and base_url.strip(), "Config 'baseUrl' must be a non-empty string")
    _require(base_url.startswith("http://") or base_url.startswith("https://"), "Config 'baseUrl' must start with http:// or https://")
    _require(isinstance(routes_raw, list) and routes_raw, "Config 'routes' must be a non-empty array")

    routes: list[RouteConfig] = []
    seen_ids: set[str] = set()
    for i, item in enumerate(routes_raw):
        _require(isinstance(item, dict), f"Route at index {i} must be an object")
        rid = item.get("id")
        rpath = item.get("path")
        rname = item.get("name")
        _require(isinstance(rid, str) and rid.strip(), f"Route at index {i} has invalid 'id'")
        _require(rid not in seen_ids, f"Duplicate route id: {rid}")
        _require(isinstance(rpath, str) and rpath.startswith("/"), f"Route '{rid}' path must start with '/'")
        _require(isinstance(rname, str) and rname.strip(), f"Route '{rid}' has invalid 'name'")
        seen_ids.add(rid)
        routes.append(RouteConfig(id=rid, path=rpath, name=rname))

    connections: list[ConnectionConfig] = []
    _require(isinstance(connections_raw, list), "Config 'connections' must be an array when provided")
    for i, item in enumerate(connections_raw):
        _require(isinstance(item, dict), f"Connection at index {i} must be an object")
        from_id = item.get("from")
        to_id = item.get("to")
        label = item.get("label", "")
        _require(isinstance(from_id, str) and from_id in seen_ids, f"Connection at index {i} has unknown 'from' route")
        _require(isinstance(to_id, str) and to_id in seen_ids, f"Connection at index {i} has unknown 'to' route")
        _require(isinstance(label, str), f"Connection at index {i} has invalid 'label'")
        connections.append(ConnectionConfig(from_id=from_id, to_id=to_id, label=label))

    return ProjectConfig(
        name=name.strip(),
        base_url=base_url.strip(),
        routes=routes,
        connections=connections,
        config_path=config_path,
    )
