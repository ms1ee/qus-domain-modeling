"""Project data model with JSON persistence under src/data/projects/."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Union

from .validators import check_ranges, normalize_categories

PACKAGE_DIR = Path(__file__).resolve().parents[1]          # src/store_forecasting_tool
DATA_DIR = PACKAGE_DIR.parent / "data"                     # src/data
PROJECTS_DIR = DATA_DIR / "projects"                       # src/data/projects

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)


def _to_float(field_name: str, value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name} must be a number, got {value!r}") from None


@dataclass
class Project:
    """A chain store project. Ratios are fractions (0.3 == 30%)."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        if not self.name:
            raise ValueError("project name cannot be empty")
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip().lower()
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, _to_float(field_name, getattr(self, field_name)))
        self.categories = normalize_categories(self.categories)
        errors = check_ranges({f: getattr(self, f) for f in NUMERIC_FIELDS})
        if errors:
            raise ValueError("; ".join(errors))

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z_\-\u4e00-\u9fff]+", "_", str(name)).strip("_")
    return cleaned or "project"


def save_project(project: Project, directory: Union[str, Path] = PROJECTS_DIR) -> Path:
    """Save a project as JSON and return the written path."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path], directory: Union[str, Path] = PROJECTS_DIR) -> Project:
    """Load a project from a JSON file path or from a project name inside the projects directory."""
    path = Path(path_or_name)
    if not path.exists():
        path = Path(directory) / f"{safe_filename(str(path_or_name))}.json"
    if not path.exists():
        raise FileNotFoundError(f"project file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("project file must contain a JSON object")
    return Project.from_dict(data)


def list_projects(directory: Union[str, Path] = PROJECTS_DIR) -> List[str]:
    """Return the names (file stems) of saved projects."""
    directory = Path(directory)
    if not directory.exists():
        return []
    return sorted(p.stem for p in directory.glob("*.json"))
