"""Data model describing one satellite store project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

FLOAT_FIELDS = (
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


@dataclass
class Project:
    """Business and operating parameters of a single satellite store.

    ``categories`` maps a category name to its share of sales (ratio).
    ``subsidy_rate``, ``price_elasticity`` and ``category_influence_factor``
    are adjustable forecasting parameters with PRD defaults (5%, 1.5, 1.0).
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
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def __post_init__(self) -> None:
        self.name = str(self.name)
        self.city = str(self.city)
        self.area = str(self.area)
        self.business_circle_type = str(self.business_circle_type)
        for attr in FLOAT_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        self.categories = {str(k): float(v) for k, v in dict(self.categories).items()}

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary representation."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})
