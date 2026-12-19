"""Project data model used by all modules."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict, fields
from typing import Any


@dataclass
class Project:
    """A single satellite store project.

    categories: mapping of category name -> proportion (ratios summing to ~1).
    Ratio fields are expressed as fractions (0.30 means 30%).
    """
    name: str = "Untitled Store"
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
    categories: dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 0.0
    daily_customers: float = 0.0
    conversion_rate: float = 0.0
    ingredient_cost_ratio: float = 0.0
    packaging_cost_ratio: float = 0.0
    monthly_rent: float = 0.0
    monthly_labor_cost: float = 0.0
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0
    # Forecasting parameters with defaults from the PRD
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if "categories" in kwargs and kwargs["categories"] is not None:
            kwargs["categories"] = {str(k): float(v) for k, v in kwargs["categories"].items()}
        return cls(**kwargs)
