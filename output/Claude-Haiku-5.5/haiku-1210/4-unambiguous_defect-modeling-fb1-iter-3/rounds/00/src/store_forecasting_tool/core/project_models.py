"""Domain model for a chain-restaurant store feasibility project."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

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
)


@dataclass
class Project:
    """A store feasibility project.

    ``categories`` maps a category name to its share of the store's sales mix.
    ``category_influence_factors`` optionally maps a category name to an influence
    factor (default 1.0) used to simulate changes in category structure.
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
    category_influence_factors: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.name = str(self.name)
        self.city = str(self.city)
        self.area = str(self.area)
        self.business_circle_type = str(self.business_circle_type)
        for attr in _NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        self.categories = {str(k): float(v) for k, v in dict(self.categories or {}).items()}
        self.category_influence_factors = {
            str(k): float(v) for k, v in dict(self.category_influence_factors or {}).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of all project fields."""
        data: Dict[str, Any] = {f.name: getattr(self, f.name) for f in dataclasses.fields(self)}
        data["categories"] = dict(self.categories)
        data["category_influence_factors"] = dict(self.category_influence_factors)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)
