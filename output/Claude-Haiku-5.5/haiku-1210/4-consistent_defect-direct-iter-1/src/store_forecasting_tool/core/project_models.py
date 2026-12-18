"""Core project data model shared by all package layers."""
from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields, replace
from typing import Any, Dict, Mapping

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Fixed entry order of the parameters (used by the CLI prompts and the report).
PARAMETER_ORDER = (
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
)

OPTIONAL_PARAMETER_ORDER = (
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

ALL_PARAMETER_ORDER = PARAMETER_ORDER + OPTIONAL_PARAMETER_ORDER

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
) + OPTIONAL_PARAMETER_ORDER

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


@dataclass
class Project:
    """A single satellite store project."""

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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary, casting numeric values."""
        known = {f.name for f in fields(cls)}
        kwargs: Dict[str, Any] = {k: v for k, v in data.items() if k in known}
        missing = [
            f.name
            for f in fields(cls)
            if f.default is MISSING and f.name not in kwargs
        ]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        for name in NUMERIC_FIELDS:
            if name in kwargs:
                kwargs[name] = float(kwargs[name])
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs["categories"]).items()
        }
        return cls(**kwargs)

    def with_changes(self, **changes: Any) -> "Project":
        """Return a copy of the project with the given fields replaced."""
        return replace(self, **changes)
