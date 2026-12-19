"""Project data model."""
from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any, Mapping

from .constants import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
)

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
    """A chain-store project. Ratios are expressed as decimals (0.3 = 30%)."""

    name: str
    city: str
    area: str                      # region / district
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict               # category name -> ratio (sums to ~1.0)
    avg_item_price: float          # list price per order
    daily_customers: float         # base daily passing traffic
    conversion_rate: float         # base in-store conversion rate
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

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a mapping, casting numeric and text fields."""
        kwargs: dict[str, Any] = {}
        for field_def in fields(cls):
            name = field_def.name
            value = data.get(name)
            if value is not None and value != "":
                kwargs[name] = value
            elif field_def.default is MISSING and field_def.default_factory is MISSING:
                raise ValueError(f"Missing required project field: {name}")

        for name in NUMERIC_FIELDS:
            if name in kwargs:
                kwargs[name] = float(kwargs[name])
        for name in TEXT_FIELDS:
            if name in kwargs:
                kwargs[name] = str(kwargs[name]).strip()

        raw_categories = kwargs.get("categories", {})
        if not isinstance(raw_categories, Mapping):
            raise ValueError("categories must be a mapping of category name to ratio")
        kwargs["categories"] = {str(k).strip(): float(v) for k, v in raw_categories.items()}
        return cls(**kwargs)
