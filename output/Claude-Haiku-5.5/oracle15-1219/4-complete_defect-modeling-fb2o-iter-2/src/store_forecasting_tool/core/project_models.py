"""Project domain model."""

from __future__ import annotations

from dataclasses import dataclass, fields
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
)

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain-restaurant store project.

    Ratios are expressed as fractions (0.30 means 30%).
    categories maps category name -> proportion (fractions, need not sum to 1;
    they are normalised by the prediction engine).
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

    def __post_init__(self) -> None:
        for attr in TEXT_FIELDS:
            setattr(self, attr, str(getattr(self, attr) or "").strip())
        for attr in NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories or {}).items()
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project into a JSON-compatible dictionary."""
        data: dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            data[item.name] = dict(value) if isinstance(value, dict) else value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary; unknown keys are ignored."""
        required = [item.name for item in fields(cls)]
        missing = [key for key in required if key not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**{key: data[key] for key in required})
