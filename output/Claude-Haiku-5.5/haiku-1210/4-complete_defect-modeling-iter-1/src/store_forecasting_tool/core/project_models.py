"""Project data model and JSON project file storage.

Project files are stored as JSON under ``src/data/projects/`` by default.
Each file contains a ``meta`` block (name, file path, creation and last
modification timestamps) and a ``project`` block with the parameters.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain store project with location, category mix and cost parameters.

    ``categories`` maps category name to its proportion (ratios summing to 1).
    ``city`` is the city name, ``area`` is the region, and
    ``business_circle_type`` describes the business district type.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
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
        """Return a JSON-serializable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, converting value types."""
        if not isinstance(data, dict):
            raise ValueError("project data must be a mapping")
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        kwargs: dict[str, Any] = {}
        for name in names:
            value = data[name]
            if name == "categories":
                if not isinstance(value, dict):
                    raise ValueError("categories must be a mapping of name to ratio")
                kwargs[name] = {str(k): float(v) for k, v in value.items()}
            elif name in _TEXT_FIELDS:
                kwargs[name] = str(value).strip()
            else:
                kwargs[name] = float(value)
        return cls(**kwargs)

    def category_ratio_sum(self) -> float:
        """Return the sum of category proportions."""
        return float(sum(self.categories.values()))


def safe_file_stem(name: str) -> str:
    """Convert a project name into a filesystem-safe file stem."""
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name).strip())
    return stem or "project"


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path used for a project name."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{safe_file_stem(name)}.json"


def read_project_meta(path: Union[str, Path]) -> dict[str, Any]:
    """Read the metadata block (name, file path, timestamps) of a project file."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return dict(data.get("meta", {}))
    return {}


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat(timespec="seconds")
    created_at = now
    if path.exists():
        try:
            created_at = read_project_meta(path).get("created_at", now)
        except (OSError, ValueError):
            created_at = now
    payload = {
        "meta": {
            "name": project.name,
            "file_path": str(path.resolve()),
            "created_at": created_at,
            "last_modified_at": now,
        },
        "project": project.to_dict(),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path],
                 directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name), directory)
    if not candidate.exists():
        raise FileNotFoundError(f"project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("invalid project file format")
    project_data = data.get("project", data)
    return Project.from_dict(project_data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> list[str]:
    """Return the names (file stems) of all saved project files."""
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
