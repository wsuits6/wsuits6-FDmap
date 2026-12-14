import re
from pathlib import Path

from .config import RouteConfig, _name_from_path, _slugify


ROUTE_RE = re.compile(r"""(?:path\s*=\s*|path\s*:\s*)(?:"([^"]+)"|'([^']+)')""")
IGNORE_PREFIXES = ("/api", "/_")
IGNORE_EXACT = {"/", "*"}


def _clean_path(raw: str) -> str | None:
    if not raw:
        return None
    p = raw.strip()
    if not p.startswith("/"):
        # sometimes react router uses relative like "about"
        if p in ("*", ""):
            return None
        p = "/" + p
    # strip trailing wildcard
    if p.endswith("/*"):
        p = p[:-2] or "/"
    # skip dynamic/complex
    if any(ch in p for ch in (":", "*", "{", "}", "(", ")")):
        return None
    if any(p.startswith(pref) for pref in IGNORE_PREFIXES):
        return None
    if len(p) > 80:
        return None
    if len(p) > 1 and p.endswith("/"):
        p = p[:-1]
    return p or "/"


def discover_routes_from_source(project_dir: Path, limit: int | None = None) -> list[RouteConfig]:
    roots = [project_dir / "src", project_dir / "app", project_dir / "pages"]
    files: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for ext in ("*.tsx", "*.ts", "*.jsx", "*.js", "*.vue"):
            files.extend(root.rglob(ext))
    # also common router files
    for cand in (project_dir / "router.tsx", project_dir / "router.ts", project_dir / "routes.tsx", project_dir / "routes.ts"):
        if cand.exists():
            files.append(cand)

    seen: set[str] = set()
    out: list[RouteConfig] = []
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for m in ROUTE_RE.finditer(text):
            raw = m.group(1) or m.group(2) or ""
            p = _clean_path(raw)
            if not p or p in seen:
                continue
            seen.add(p)
            rid = _slugify(p)
            out.append(RouteConfig(id=rid, path=p, name=_name_from_path(p)))
            if limit is not None and len(out) >= limit:
                return out
    # ensure home first if present
    out.sort(key=lambda r: (0 if r.path == "/" else 1, r.path.count("/"), r.path))
    return out
