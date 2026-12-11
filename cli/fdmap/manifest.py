import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class CaptureResult:
    route_id: str
    route_name: str
    path: str
    url: str
    viewport: str
    status: str  # "ok" | "failed"
    screenshot: Optional[str] = None
    error: Optional[str] = None
    title: Optional[str] = None


@dataclass
class ScreenEntry:
    id: str
    routeId: str
    name: str
    path: str
    url: str
    viewport: str
    status: str
    screenshot: Optional[str] = None
    error: Optional[str] = None
    title: Optional[str] = None


@dataclass
class ConnectionEntry:
    from_: str
    to: str
    label: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"from": self.from_, "to": self.to, "label": self.label}


@dataclass
class Manifest:
    name: str
    baseUrl: str
    generatedAt: str
    viewports: dict[str, dict[str, int]]
    screens: list[ScreenEntry]
    connections: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "baseUrl": self.baseUrl,
            "generatedAt": self.generatedAt,
            "viewports": self.viewports,
            "screens": [asdict(s) for s in self.screens],
            "connections": self.connections,
        }


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))
