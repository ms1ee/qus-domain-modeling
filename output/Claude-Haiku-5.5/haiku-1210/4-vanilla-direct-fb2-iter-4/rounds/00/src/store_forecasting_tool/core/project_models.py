"""Project data model and JSON persistence."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Dict, List, Optional, Union

from .constants import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"

_NUMERIC_FIELDS = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


@dataclass
class Project:
    """A single store planning project.

    ``categories`` maps category name to its share of sales (three-level
    category composition, e.g. ``{"main": 0.45, "side": 0.25, "drink": 0.30}``).
    """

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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        for field_name in _NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.name = str(self.name)
        self.city = str(self.city)
        self.area = str(self.area)
        self.business_circle_type = str(self.business_circle_type)
        self.categories = {str(k): float(v) for k, v in dict(self.categories).items()}

    def to_dict(self) -> dict:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)

    def with_changes(self, **changes) -> "Project":
        """Return a copy of the project with some attributes replaced."""
        return replace(self, **changes)


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-.]+", "_", name.strip())
    return stem or "project"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path],
                 directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name."""
    candidate = Path(name_or_path)
    if candidate.is_file():
        path = candidate
    else:
        target_dir = Path(directory) if directory else PROJECTS_DIR
        file_name = str(name_or_path)
        if not file_name.endswith(".json"):
            file_name = f"{_safe_stem(file_name)}.json"
        path = target_dir / file_name
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_names(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.is_dir():
        return []
    return sorted(path.stem for path in target_dir.glob("*.json"))
