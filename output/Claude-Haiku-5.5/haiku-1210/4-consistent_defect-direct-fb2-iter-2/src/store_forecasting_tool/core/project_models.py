"""Project data model."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Dict, Mapping

from .defaults import (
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
    "category_influence_factor",
)
STRING_FIELDS = ("name", "city", "area", "business_circle_type")


def clean_categories(categories: Any) -> Dict[str, float]:
    """Return a cleaned ``{category name: ratio}`` dict."""
    cleaned: Dict[str, float] = {}
    if not categories:
        return cleaned
    for key, value in dict(categories).items():
        name = str(key).strip()
        if name:
            cleaned[name] = float(value)
    return cleaned


@dataclass
class Project:
    """A chain-store project with location, category and cost parameters."""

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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        for field_name in STRING_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name) or "").strip())
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.categories = clean_categories(self.categories)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a plain dictionary."""
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with selected fields replaced."""
        return dataclasses.replace(self, **changes)
