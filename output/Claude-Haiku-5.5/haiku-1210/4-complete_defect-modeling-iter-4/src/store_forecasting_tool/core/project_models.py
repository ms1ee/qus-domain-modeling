"""Project data model for satellite store planning."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Fields whose values are stored as floats.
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
    "price_elasticity_coefficient",
    "category_influence_factor",
)

# Fields expressed as a proportion between 0 and 1.
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)


@dataclass
class Project:
    """A satellite store project: location, categories and cost parameters."""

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
    price_elasticity_coefficient: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories or {}).items()
        }
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {item.name for item in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})
