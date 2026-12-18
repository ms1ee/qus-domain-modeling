"""Project data model shared by all modules."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any


STRING_FIELDS: tuple[str, ...] = ("name", "city", "area", "business_circle_type")
CATEGORY_FIELD: str = "categories"


@dataclass
class Project:
    """A single satellite store project.

    ``categories`` maps a category name to its proportion of sales (0..1).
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

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary representation."""
        data: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            data[item.name] = dict(value) if item.name == CATEGORY_FIELD else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, converting value types."""
        missing = [item.name for item in fields(cls) if item.name not in data]
        if missing:
            raise KeyError(f"Missing project fields: {', '.join(missing)}")
        kwargs: dict[str, Any] = {}
        for item in fields(cls):
            value = data[item.name]
            if item.name in STRING_FIELDS:
                kwargs[item.name] = str(value)
            elif item.name == CATEGORY_FIELD:
                kwargs[item.name] = {str(k): float(v) for k, v in dict(value).items()}
            else:
                kwargs[item.name] = float(value)
        return cls(**kwargs)


# Parameters in the fixed order in which they are entered.
PARAMETER_ORDER: tuple[str, ...] = tuple(item.name for item in fields(Project))

# Numeric parameters (everything except text fields and categories).
NUMERIC_FIELDS: tuple[str, ...] = tuple(
    name for name in PARAMETER_ORDER if name not in STRING_FIELDS and name != CATEGORY_FIELD
)
