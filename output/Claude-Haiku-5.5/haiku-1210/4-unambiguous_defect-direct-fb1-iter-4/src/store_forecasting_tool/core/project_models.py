"""Project data model describing one satellite store."""
from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any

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
    """A single satellite store project.

    ``categories`` maps a category name to its share of the menu (ratios that should sum to 1).
    ``subsidy_rate``, ``price_elasticity`` and ``category_influence`` are simulation parameters
    with defaults 0.05, 1.5 and 1.0.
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
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary, coercing types and checking required fields."""
        known = {f.name: f for f in fields(cls)}
        missing = [
            name
            for name, f in known.items()
            if f.default is MISSING and f.default_factory is MISSING and name not in data
        ]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")

        kwargs: dict[str, Any] = {name: data[name] for name in known if name in data}
        for name in TEXT_FIELDS:
            if name in kwargs:
                kwargs[name] = str(kwargs[name]).strip()
        for name in NUMERIC_FIELDS:
            if name in kwargs:
                kwargs[name] = float(kwargs[name])
        kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        return cls(**kwargs)
