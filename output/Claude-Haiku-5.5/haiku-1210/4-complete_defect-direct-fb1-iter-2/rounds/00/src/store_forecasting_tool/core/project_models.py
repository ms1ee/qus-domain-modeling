"""Project data model and JSON project persistence."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

_SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = _SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """Complete input set describing one store."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict  # category name -> ratio
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float
    commission_rate: float
    platform_fee_rate: float
    initial_investment: float

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            data[f.name] = dict(value) if f.name == "categories" else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        kwargs: dict[str, Any] = {}
        missing: list[str] = []
        for f in fields(cls):
            if f.name not in data:
                missing.append(f.name)
                continue
            kwargs[f.name] = _coerce_field(f.name, data[f.name])
        if missing:
            raise ValueError(f"Missing project fields: {', '.join(missing)}")
        return cls(**kwargs)


def _coerce_field(name: str, value: Any) -> Any:
    if name == "categories":
        if isinstance(value, str):
            value = parse_category_text(value)
        return {str(k): float(v) for k, v in dict(value).items()}
    if name in _TEXT_FIELDS:
        return str(value).strip()
    return float(value)


def parse_category_text(text: str) -> dict[str, float]:
    """Parse ``name:ratio`` pairs (separated by , ; or |) or a JSON object into a dict."""
    text = str(text).strip()
    if not text:
        return {}
    if text.startswith("{"):
        return {str(k): float(v) for k, v in json.loads(text).items()}
    result: dict[str, float] = {}
    for chunk in re.split(r"[;,|]", text):
        if not chunk.strip():
            continue
        if ":" not in chunk:
            raise ValueError(f"Invalid category entry {chunk.strip()!r}; expected name:ratio")
        name, raw = chunk.rsplit(":", 1)
        raw = raw.strip()
        if raw.endswith("%"):
            value = float(raw[:-1]) / 100.0
        else:
            value = float(raw)
        result[name.strip()] = value
    return result


def normalize_categories(categories: dict[str, float]) -> dict[str, float]:
    """Scale category ratios so that they sum to 1 (no-op when the total is not positive)."""
    total = sum(float(v) for v in categories.values())
    if total <= 0:
        return dict(categories)
    return {k: float(v) / total for k, v in categories.items()}


def safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{safe_file_stem(name)}.json"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Write a project to ``<directory>/<name>.json`` (default: src/data/projects/)."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{safe_file_stem(project.name)}.json"
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(name_or_path: str | Path) -> Project:
    """Load a project from a JSON file path or from a project name in src/data/projects/."""
    candidate = Path(name_or_path)
    if candidate.exists() and candidate.is_file():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects(directory: str | Path | None = None) -> list[str]:
    """Return the names (file stems) of stored projects."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(p.stem for p in target_dir.glob("*.json"))
