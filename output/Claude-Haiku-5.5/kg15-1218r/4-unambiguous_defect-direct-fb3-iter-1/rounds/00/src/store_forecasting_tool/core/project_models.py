"""Project data model used throughout the forecasting system."""

from __future__ import annotations

from dataclasses import dataclass, asdict, fields
from typing import Any, Dict, Mapping


@dataclass
class Project:
    """A single satellite store project.

    Ratios and rates are fractions in [0, 1] (e.g. 0.05 means 5%).
    ``categories`` maps a category name to its share of the menu (ratios).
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

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a mapping (e.g. parsed JSON)."""
        known = {f.name for f in fields(cls)}
        kwargs: Dict[str, Any] = {k: v for k, v in data.items() if k in known}
        if "categories" in kwargs:
            raw = kwargs["categories"] or {}
            kwargs["categories"] = {str(k): float(v) for k, v in dict(raw).items()}
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ValueError(f"Invalid project data: {exc}") from exc
