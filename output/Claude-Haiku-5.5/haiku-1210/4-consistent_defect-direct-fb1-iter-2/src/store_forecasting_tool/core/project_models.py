"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

BUSINESS_CIRCLE_TYPES = (
    "CBD",
    "Office Park",
    "University",
    "Residential",
    "Community",
    "Tourist",
    "Transport Hub",
    "Other",
)

# Fields holding numeric values (floats).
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
)

# Fields expressed as fractions in the range 0..1 (percent input is accepted).
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


@dataclass
class Project:
    """A chain-restaurant store project.

    categories: mapping of category name -> proportion (ratios should sum to 1).
    Ratio fields are fractions (0.30 means 30%).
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

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [f.name for f in fields(cls) if f.name not in data]
        if missing:
            raise KeyError("Missing project field(s): " + ", ".join(missing))
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            value = data[f.name]
            if f.name == "categories":
                value = {str(k): float(v) for k, v in dict(value).items()}
            elif f.name in NUMERIC_FIELDS:
                value = float(value)
            else:
                value = str(value)
            kwargs[f.name] = value
        return cls(**kwargs)


# Parameter entry order (dataclass field order).
PROJECT_FIELD_ORDER = tuple(f.name for f in fields(Project))
