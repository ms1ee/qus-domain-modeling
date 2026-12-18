"""Data model describing a single satellite store project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any

DEFAULT_CATEGORIES: dict[str, float] = {"staple": 0.5, "snack": 0.2, "drink": 0.3}


@dataclass
class Project:
    """A satellite store project.

    categories: mapping of category name -> share of the menu (ratios, ideally summing to 1).
    platform_subsidy_rate / price_elasticity / category_influence_factor are the
    adjustable simulation parameters of the forecasting engine.
    """

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = "residential"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CATEGORIES))
    avg_item_price: float = 35.0
    daily_customers: float = 500.0
    conversion_rate: float = 0.5
    ingredient_cost_ratio: float = 0.35
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 25000.0
    monthly_labor_cost: float = 45000.0
    monthly_marketing_cost: float = 6000.0
    commission_rate: float = 0.15
    platform_fee_rate: float = 0.006
    initial_investment: float = 300000.0
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        names = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        return cls(**kwargs)
