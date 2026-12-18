"""Core data models for the store forecasting tool."""
from __future__ import annotations

from dataclasses import MISSING, dataclass, fields
from typing import Any, Dict


@dataclass
class TieredCostRule:
    """A tiered cost rule: a discount applies once monthly orders reach a threshold."""

    threshold: float
    discount_rate: float
    description: str = ""
    cost_item: str = "ingredient"

    def applies(self, monthly_orders: float) -> bool:
        return monthly_orders >= self.threshold


@dataclass
class Project:
    """A single satellite store project and all its business parameters.

    Ratio fields (ingredient_cost_ratio, packaging_cost_ratio, commission_rate,
    platform_fee_rate) are fractions of the average item price.
    categories maps category name -> proportion (ratios should sum to 1).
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
    price_elasticity_coefficient: float = 1.5
    category_influence_factor: float = 1.0
    file_path: str = ""
    created_at: str = ""
    last_saved_at: str = ""

    def copy_with(self, **changes: Any) -> "Project":
        """Return a new Project with the given fields replaced."""
        kwargs = {f.name: getattr(self, f.name) for f in fields(self)}
        kwargs["categories"] = dict(self.categories)
        kwargs.update(changes)
        return Project(**kwargs)

    def to_dict(self) -> Dict[str, Any]:
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        missing = [
            f.name
            for f in fields(cls)
            if f.name not in kwargs and f.default is MISSING and f.default_factory is MISSING
        ]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        return cls(**kwargs)
