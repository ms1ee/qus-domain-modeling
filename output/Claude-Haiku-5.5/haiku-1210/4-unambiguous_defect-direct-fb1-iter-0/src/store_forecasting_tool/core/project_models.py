"""Project data model shared by all modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any

TEXT_FIELDS: tuple[str, ...] = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS: tuple[str, ...] = (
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

RATIO_FIELDS: tuple[str, ...] = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


@dataclass
class Project:
    """A chain-store project with geographic, category and cost parameters.

    categories maps a category name to its share of sales (ratio, 0-1).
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
        """Return a JSON-serializable dictionary representation."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a Project from a dictionary (e.g. parsed JSON)."""
        field_names = [f.name for f in fields(cls)]
        missing = [name for name in field_names if name not in data]
        if missing:
            raise ValueError("Project data is missing fields: " + ", ".join(missing))
        kwargs: dict[str, Any] = {}
        for name in field_names:
            value = data[name]
            if name == "categories":
                kwargs[name] = {str(k): float(v) for k, v in dict(value).items()}
            elif name in NUMERIC_FIELDS:
                kwargs[name] = float(value)
            else:
                kwargs[name] = str(value)
        return cls(**kwargs)
