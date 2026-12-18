"""Project data model with JSON persistence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PACKAGE_DIR = Path(__file__).resolve().parents[1]   # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                        # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"

PROJECT_VERSION = "1.0"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
# (order threshold per day, ingredient discount rate)
DEFAULT_INGREDIENT_TIERS: Tuple[Tuple[float, float], ...] = ((300.0, 0.03), (500.0, 0.06))


def _safe_file_stem(name: str) -> str:
    stem = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name).strip("_")
    return stem or "project"


class Project:
    """A satellite store project: location, category mix, cost parameters and forecast settings."""

    def __init__(
        self,
        name,
        city,
        area,
        business_circle_type,
        longitude,
        latitude,
        categories,
        avg_item_price,
        daily_customers,
        conversion_rate,
        ingredient_cost_ratio,
        packaging_cost_ratio,
        monthly_rent,
        monthly_labor_cost,
        monthly_marketing_cost,
        commission_rate,
        platform_fee_rate,
        initial_investment,
    ):
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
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

        # Forecast / cost settings (adjustable after creation).
        self.version = PROJECT_VERSION
        self.file_path: Optional[str] = None
        self.platform_subsidy_rate = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR
        self.ingredient_cost_tiers: List[Tuple[float, float]] = [
            (float(t), float(r)) for t, r in DEFAULT_INGREDIENT_TIERS
        ]

    @property
    def region(self) -> str:
        """Alias of ``area`` (the region)."""
        return self.area

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
            "avg_item_price": self.avg_item_price,
            "daily_customers": self.daily_customers,
            "conversion_rate": self.conversion_rate,
            "ingredient_cost_ratio": self.ingredient_cost_ratio,
            "packaging_cost_ratio": self.packaging_cost_ratio,
            "monthly_rent": self.monthly_rent,
            "monthly_labor_cost": self.monthly_labor_cost,
            "monthly_marketing_cost": self.monthly_marketing_cost,
            "commission_rate": self.commission_rate,
            "platform_fee_rate": self.platform_fee_rate,
            "initial_investment": self.initial_investment,
            "version": self.version,
            "platform_subsidy_rate": self.platform_subsidy_rate,
            "price_elasticity": self.price_elasticity,
            "category_influence_factor": self.category_influence_factor,
            "ingredient_cost_tiers": [[t, r] for t, r in self.ingredient_cost_tiers],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        project = cls(
            name=data.get("name", "Unnamed Store"),
            city=data.get("city", ""),
            area=data.get("area", data.get("region", "")),
            business_circle_type=data.get("business_circle_type", "mixed"),
            longitude=data.get("longitude", 0.0),
            latitude=data.get("latitude", 0.0),
            categories=data.get("categories", {"Other": 1.0}),
            avg_item_price=data.get("avg_item_price", 0.0),
            daily_customers=data.get("daily_customers", 0.0),
            conversion_rate=data.get("conversion_rate", 0.0),
            ingredient_cost_ratio=data.get("ingredient_cost_ratio", 0.0),
            packaging_cost_ratio=data.get("packaging_cost_ratio", 0.0),
            monthly_rent=data.get("monthly_rent", 0.0),
            monthly_labor_cost=data.get("monthly_labor_cost", 0.0),
            monthly_marketing_cost=data.get("monthly_marketing_cost", 0.0),
            commission_rate=data.get("commission_rate", 0.0),
            platform_fee_rate=data.get("platform_fee_rate", 0.0),
            initial_investment=data.get("initial_investment", 0.0),
        )
        project.platform_subsidy_rate = float(data.get("platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        project.category_influence_factor = float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
        )
        tiers = data.get("ingredient_cost_tiers")
        if tiers:
            project.ingredient_cost_tiers = [(float(t), float(r)) for t, r in tiers]
        project.version = str(data.get("version", PROJECT_VERSION))
        return project

    def save(self, file_path: Optional[str] = None) -> str:
        """Save the project as JSON. Defaults to ``src/data/projects/<name>.json``."""
        path = Path(file_path) if file_path else PROJECTS_DIR / f"{_safe_file_stem(self.name)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2, ensure_ascii=False)
        self.file_path = str(path)
        return str(path)

    @classmethod
    def load(cls, file_path: str) -> "Project":
        path = Path(file_path)
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(path)
        return project

    def validate(self) -> Tuple[List[str], List[str]]:
        """Return ``(errors, warnings)`` for this project."""
        from .validation import validate_project

        return validate_project(self)

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def list_saved_projects() -> List[Path]:
    """List JSON project files stored under ``src/data/projects/``."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
