"""Project data model."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, asdict, fields, replace
from typing import Any, Dict

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

NUMERIC_FIELD_NAMES = (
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
    "category_influence",
)


@dataclass
class Project:
    """A chain store project with location, category mix and cost parameters.

    ``categories`` maps a three-level category name to its proportion (ratio).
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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        self.name = str(self.name)
        self.city = str(self.city)
        self.area = str(self.area)
        self.business_circle_type = str(self.business_circle_type)
        self.categories = {str(k).strip(): float(v) for k, v in dict(self.categories).items()}
        for field_name in NUMERIC_FIELD_NAMES:
            setattr(self, field_name, float(getattr(self, field_name)))

    def to_dict(self) -> Dict[str, Any]:
        """Return the project as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new project with the given fields replaced."""
        return replace(self, **changes)


__all__ = ["Project", "NUMERIC_FIELD_NAMES", "dataclasses"]
