"""Data model for a satellite store business project."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Dict

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A satellite store project.

    categories: dict mapping category name -> share of sales (0-1).
    platform_subsidy_rate, price_elasticity and category_influence_factor are
    optional simulation parameters with defaults 0.05, 1.5 and 1.0.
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
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def __post_init__(self) -> None:
        for field_name in TEXT_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name)).strip())
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }
        for field in dataclasses.fields(self):
            if field.name in TEXT_FIELDS or field.name == "categories":
                continue
            setattr(self, field.name, float(getattr(self, field.name)))

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {field.name for field in dataclasses.fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)
