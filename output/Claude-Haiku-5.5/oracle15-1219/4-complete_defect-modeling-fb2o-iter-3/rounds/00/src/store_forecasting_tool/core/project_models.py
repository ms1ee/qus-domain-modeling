"""Project data model with JSON persistence."""

from __future__ import annotations

import copy
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .validation import validate_project

SRC_DIR = Path(__file__).resolve().parents[2]
PROJECTS_DIR = SRC_DIR / "data" / "projects"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

CONSTRUCTOR_FIELDS = (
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

FORECAST_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence")


def safe_file_name(name: str) -> str:
    """Convert a project name into a file-system friendly name."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_")
    return cleaned or "project"


def _parse_datetime(value: Any) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return None


class Project:
    """A store project: location, category mix, cost parameters and forecast settings."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
    ) -> None:
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k): float(v) for k, v in dict(categories or {}).items()}
        self.avg_item_price = float(avg_item_price)
        self.daily_customers = float(daily_customers)
        self.conversion_rate = float(conversion_rate)
        self.ingredient_cost_ratio = float(ingredient_cost_ratio)
        self.packaging_cost_ratio = float(packaging_cost_ratio)
        self.monthly_rent = float(monthly_rent)
        self.monthly_labor_cost = float(monthly_labor_cost)
        self.monthly_marketing_cost = float(monthly_marketing_cost)
        self.commission_rate = float(commission_rate)
        self.platform_fee_rate = float(platform_fee_rate)
        self.initial_investment = float(initial_investment)

        # Forecast parameters (adjustable, not part of the constructor)
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence = DEFAULT_CATEGORY_INFLUENCE

        # Metadata
        now = datetime.now()
        self.file_path = ""
        self.created_at = now
        self.last_modified_at = now

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    def constructor_kwargs(self) -> Dict[str, Any]:
        return {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        data.update(self.constructor_kwargs())
        for field in FORECAST_FIELDS:
            data[field] = getattr(self, field)
        data["file_path"] = self.file_path
        data["created_at"] = self.created_at.isoformat()
        data["last_modified_at"] = self.last_modified_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in CONSTRUCTOR_FIELDS}
        project = cls(**kwargs)
        for field in FORECAST_FIELDS:
            if field in data:
                setattr(project, field, float(data[field]))
        project.file_path = str(data.get("file_path", ""))
        created = _parse_datetime(data.get("created_at"))
        modified = _parse_datetime(data.get("last_modified_at"))
        if created:
            project.created_at = created
        if modified:
            project.last_modified_at = modified
        return project

    def save(self, path: Union[str, Path, None] = None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        if path is None:
            target = PROJECTS_DIR / f"{safe_file_name(self.name)}.json"
        else:
            target = Path(path)
            if target.is_dir():
                target = target / f"{safe_file_name(self.name)}.json"
            elif not target.suffix:
                target = target.with_suffix(".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_modified_at = datetime.now()
        self.file_path = str(target.resolve())
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        """Load a project JSON file. Relative names are resolved under PROJECTS_DIR."""
        source = Path(path)
        if not source.exists() and not source.is_absolute():
            source = PROJECTS_DIR / source
        if not source.exists() and source.suffix == "":
            source = source.with_suffix(".json")
        if not source.exists():
            raise FileNotFoundError(f"Project file not found: {path}")
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        if not project.file_path:
            project.file_path = str(source.resolve())
        return project

    def copy(self) -> "Project":
        return copy.deepcopy(self)

    def validate(self) -> List[str]:
        return validate_project(self)


def list_projects() -> List[Path]:
    """Return saved project files under src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
