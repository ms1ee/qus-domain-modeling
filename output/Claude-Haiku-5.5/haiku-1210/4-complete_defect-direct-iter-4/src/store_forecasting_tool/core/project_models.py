"""Project data model and location constants."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict

from .constants import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)

# src/data  (this file lives in src/store_forecasting_tool/core/)
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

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
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain-store project: location, categories, cost parameters and key drivers."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]          # category name -> ratio (share of sales mix)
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

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        raw_categories = kwargs.get("categories") or {}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(raw_categories).items()}
        for name in NUMERIC_FIELDS:
            if name in kwargs:
                kwargs[name] = float(kwargs[name])
        for name in TEXT_FIELDS:
            if name in kwargs:
                kwargs[name] = "" if kwargs[name] is None else str(kwargs[name])
        return cls(**kwargs)
