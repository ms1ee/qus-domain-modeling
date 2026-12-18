"""Project data model and shared path constants."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

PROJECT_FIELDS = (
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

SETTING_FIELDS = (
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

_DEFAULTS: Dict[str, Any] = {
    "name": "",
    "city": "",
    "area": "",
    "business_circle_type": "other",
    "longitude": 0.0,
    "latitude": 0.0,
    "categories": {},
    "avg_item_price": 30.0,
    "daily_customers": 0.0,
    "conversion_rate": 0.0,
    "ingredient_cost_ratio": 0.0,
    "packaging_cost_ratio": 0.0,
    "monthly_rent": 0.0,
    "monthly_labor_cost": 0.0,
    "monthly_marketing_cost": 0.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.0,
    "initial_investment": 0.0,
}


def normalize_key(text: Any) -> str:
    """Convert a label such as 'Main Dish' or 'transport-hub' into 'main_dish'."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).strip().lower()).strip("_")


class Project:
    """A chain-store project: location, category mix, prices, costs and settings.

    Ratio fields are stored as fractions (0.35 means 35%).
    ``categories`` maps category name -> ratio (any positive scale; it is normalised).
    Settings (platform subsidy, price elasticity, category influence factor) are
    instance attributes with defaults and can be changed after construction.
    """

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Mapping[str, float],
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
        self.business_circle_type = normalize_key(business_circle_type) or "other"
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {
            str(k).strip(): float(v) for k, v in dict(categories or {}).items()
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

        self.platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def normalized_categories(self) -> Dict[str, float]:
        """Return category ratios keyed by normalised name, summing to 1."""
        positive = {k: v for k, v in self.categories.items() if v > 0}
        total = sum(positive.values())
        if total <= 0:
            return {}
        return {normalize_key(k): v / total for k, v in positive.items()}

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for field in PROJECT_FIELDS:
            data[field] = getattr(self, field)
        for field in SETTING_FIELDS:
            data[field] = getattr(self, field)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        values = {field: data.get(field, default) for field, default in _DEFAULTS.items()}
        project = cls(**values)
        for field in SETTING_FIELDS:
            if field in data and data[field] is not None:
                setattr(project, field, float(data[field]))
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def optional_float(value: Optional[Any], default: float) -> float:
    """Return float(value) or default when value is None or blank."""
    if value is None or str(value).strip() == "":
        return default
    return float(value)
