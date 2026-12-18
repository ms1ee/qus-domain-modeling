"""Project data model shared by all modules."""

from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Order in which parameters are entered; used to order key factors in reports.
PARAMETER_ORDER = [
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
]

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


@dataclass
class Project:
    """A store project: location, category mix, prices and cost parameters.

    Rates (conversion, cost ratios, commission, platform fee, subsidy) are fractions,
    e.g. 0.35 means 35%. Monetary values are in local currency.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def customer_unit_price(self) -> float:
        """Average price paid by the customer after the platform subsidy."""
        return self.avg_item_price * (1.0 - self.platform_subsidy_rate)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        required = [
            f.name
            for f in fields(cls)
            if f.default is MISSING and f.default_factory is MISSING
        ]
        missing = [name for name in required if name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: dict[str, Any] = {k: v for k, v in data.items() if k in known}
        for name in TEXT_FIELDS:
            if name in kwargs:
                kwargs[name] = "" if kwargs[name] is None else str(kwargs[name])
        for name in NUMERIC_FIELDS:
            if name in kwargs:
                kwargs[name] = float(kwargs[name])
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs.get("categories") or {}).items()
        }
        return cls(**kwargs)
