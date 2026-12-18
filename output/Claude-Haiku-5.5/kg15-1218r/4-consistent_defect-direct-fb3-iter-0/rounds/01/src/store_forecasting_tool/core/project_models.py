"""Core data model describing a satellite store project."""
from __future__ import annotations

from dataclasses import dataclass, asdict, fields
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
OPERATING_DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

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

# Fixed input order used by the CLI, the reports and the key-factor listing.
PARAMETER_ORDER = (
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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)


@dataclass
class Project:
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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        missing = [f.name for f in fields(cls)
                   if f.default is f.default_factory is None_sentinel() and f.name not in kwargs]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**kwargs)


def None_sentinel() -> Any:
    """Return the dataclass MISSING sentinel for required-field detection."""
    from dataclasses import MISSING
    return MISSING
