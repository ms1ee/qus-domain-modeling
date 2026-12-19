"""Project data model and JSON project file persistence."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Optional

_SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = _SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)
FIELD_NAMES = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
)


@dataclass
class Project:
    """A chain-store project described by geography, categories and cost parameters.

    ``categories`` maps category name to its share of the menu (ratios).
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

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for attr in NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        if not isinstance(self.categories, dict):
            raise TypeError("categories must be a dict of category name to ratio")
        self.categories = {str(k).strip(): float(v) for k, v in self.categories.items()}

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            data[f.name] = dict(value) if isinstance(value, dict) else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        missing = [name for name in FIELD_NAMES if name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**{name: data[name] for name in FIELD_NAMES})


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    """Return the JSON file path used for a project name."""
    safe = re.sub(r"[^\w\-]+", "_", str(name).strip()) or "project"
    return (Path(directory) if directory else PROJECTS_DIR) / f"{safe}.json"


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under src/data/projects/ (or the given directory)."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str, directory: Optional[Path] = None) -> Project:
    """Load a project by name (stored file) or by explicit .json path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(name_or_path, directory)
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return Project.from_dict(data)


def list_project_names(directory: Optional[Path] = None) -> list[str]:
    """List the names (file stems) of stored project files."""
    folder = Path(directory) if directory else PROJECTS_DIR
    if not folder.exists():
        return []
    return sorted(p.stem for p in folder.glob("*.json"))
