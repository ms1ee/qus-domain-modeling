"""Project data model with JSON persistence."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .paths import PROJECTS_DIR

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

CORE_FIELDS = (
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


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def default_project_path(name: str) -> Path:
    """Return the default JSON path of a project inside src/data/projects/."""
    return PROJECTS_DIR / f"{name}.json"


def list_saved_projects() -> List[Path]:
    """Return all JSON project files stored in the projects directory."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


class Project:
    """A store project: location, category mix, unit economics and cost parameters.

    ``categories`` maps category name -> proportion (fractions in 0..1).
    Forecast parameters (subsidy rate, price elasticity, category influence)
    are adjustable attributes with defaults from the PRD.
    """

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
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories).items()
        }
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

        # Adjustable forecast parameters
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE
        self.category_influences: Dict[str, float] = {}

        now = _now_iso()
        self.created_at: str = now
        self.last_modified_at: str = now
        self.file_path: Optional[str] = None

    # ------------------------------------------------------------------ #
    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = _now_iso()

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in CORE_FIELDS}
        data.update(
            {
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence_factor": self.category_influence_factor,
                "category_influences": dict(self.category_influences),
                "created_at": self.created_at,
                "last_modified_at": self.last_modified_at,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs = {field: data[field] for field in CORE_FIELDS}
        project = cls(**kwargs)
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(
            data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY)
        )
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE)
        )
        project.category_influences = {
            str(k): float(v) for k, v in dict(data.get("category_influences", {})).items()
        }
        project.created_at = data.get("created_at", project.created_at)
        project.last_modified_at = data.get("last_modified_at", project.last_modified_at)
        return project

    def save(self, path: Union[str, Path, None] = None) -> Path:
        """Save the project as JSON. Default location: src/data/projects/<name>.json."""
        target = Path(path) if path is not None else default_project_path(self.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.touch()
        with open(target, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target.resolve())
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        """Load a project from a JSON file (absolute, relative, or name in projects dir)."""
        target = Path(path)
        if not target.exists():
            candidate = PROJECTS_DIR / target.name
            if candidate.exists():
                target = candidate
            else:
                raise FileNotFoundError(f"Project file not found: {path}")
        with open(target, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(target.resolve())
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"
