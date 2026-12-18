"""Project data model and JSON persistence."""
from __future__ import annotations

import json
from dataclasses import dataclass, asdict, fields
from pathlib import Path
from typing import Optional

from .paths import PROJECTS_DIR

TEXT_FIELD_NAMES = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A single chain-restaurant store project.

    categories: dict mapping category name -> ratio (share of sales, ideally summing to 1).
    city and area (the region) and business_circle_type are strings.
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

    def to_dict(self) -> dict:
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs = {}
        for name in names:
            value = data[name]
            if name == "categories":
                kwargs[name] = {str(k): float(v) for k, v in dict(value).items()}
            elif name in TEXT_FIELD_NAMES:
                kwargs[name] = str(value)
            else:
                try:
                    kwargs[name] = float(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Field '{name}' must be numeric, got {value!r}") from exc
        return cls(**kwargs)


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / f"{name}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under src/data/projects/ (or the given directory)."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str, directory: Optional[Path] = None) -> Project:
    """Load a project by name (from the projects directory) or by explicit file path."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        path = project_file_path(name_or_path, directory)
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> list:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.is_dir():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
