"""Project data model with JSON persistence."""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .cost_rules import (
    TieredCostRule,
    default_ingredient_tiers,
    default_platform_fee_tiers,
)

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # src/store_forecasting_tool
SRC_DIR = Path(__file__).resolve().parents[2]      # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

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
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
NUMERIC_FIELDS = tuple(
    f for f in CONSTRUCTOR_FIELDS if f not in TEXT_FIELDS and f != "categories"
)


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def _parse_datetime(text: Any, fallback: datetime) -> datetime:
    try:
        return datetime.fromisoformat(str(text))
    except (TypeError, ValueError):
        return fallback


class Project:
    """A store project: geographic, location, category, and cost inputs."""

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
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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

        # Metadata and adjustable forecast parameters (with defaults).
        self.project_id = uuid.uuid4().hex[:12]
        self.created_at = datetime.now()
        self.last_modified_at = self.created_at
        self.file_path: Optional[str] = None
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.ingredient_tiers: List[TieredCostRule] = default_ingredient_tiers()
        self.platform_fee_tiers: List[TieredCostRule] = default_platform_fee_tiers()

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    def copy(self) -> "Project":
        return copy.deepcopy(self)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in CONSTRUCTOR_FIELDS}
        data.update(
            {
                "project_id": self.project_id,
                "created_at": self.created_at.isoformat(),
                "last_modified_at": self.last_modified_at.isoformat(),
                "platform_subsidy_rate": float(self.platform_subsidy_rate),
                "price_elasticity": float(self.price_elasticity),
                "category_influence_factor": float(self.category_influence_factor),
                "ingredient_tiers": [rule.to_dict() for rule in self.ingredient_tiers],
                "platform_fee_tiers": [rule.to_dict() for rule in self.platform_fee_tiers],
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [field for field in CONSTRUCTOR_FIELDS if field not in data]
        if missing:
            raise ValueError("Missing project fields: " + ", ".join(missing))
        project = cls(**{field: data[field] for field in CONSTRUCTOR_FIELDS})
        project.project_id = str(data.get("project_id", project.project_id))
        project.created_at = _parse_datetime(data.get("created_at"), project.created_at)
        project.last_modified_at = _parse_datetime(data.get("last_modified_at"), project.created_at)
        project.platform_subsidy_rate = float(
            data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE)
        )
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        project.ingredient_tiers = [
            TieredCostRule.from_dict(r)
            for r in data.get("ingredient_tiers", [r.to_dict() for r in default_ingredient_tiers()])
        ]
        project.platform_fee_tiers = [
            TieredCostRule.from_dict(r)
            for r in data.get("platform_fee_tiers", [r.to_dict() for r in default_platform_fee_tiers()])
        ]
        return project

    def save(self, path: Union[str, Path, None] = None) -> Path:
        """Save as JSON. Defaults to src/data/projects/<name>.json."""
        if path is None:
            target = PROJECTS_DIR / f"{safe_filename(self.name)}.json"
        else:
            target = Path(path)
        if target.suffix.lower() != ".json":
            target = target.with_suffix(".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_modified_at = datetime.now()
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target.resolve())
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        target = Path(path)
        if not target.exists() and not target.is_absolute():
            candidate = PROJECTS_DIR / target
            if candidate.exists():
                target = candidate
        if not target.exists():
            raise FileNotFoundError(f"Project file not found: {path}")
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(target.resolve())
        return project


def list_saved_projects() -> List[Path]:
    """Return JSON project files under src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
