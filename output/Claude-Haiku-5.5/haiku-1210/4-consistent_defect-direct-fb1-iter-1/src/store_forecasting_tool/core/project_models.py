"""Project data model for the satellite store forecasting tool."""

from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

TEXT_FIELD_NAMES = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A satellite store project.

    ``categories`` maps a category name to its share of sales (ratios should sum to 1).
    ``area`` is the region; ``business_circle_type`` is the business district type.
    ``subsidy_rate``, ``price_elasticity`` and ``category_influence`` are scenario
    parameters with defaults 5%, 1.5 and 1.0 respectively.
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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        all_fields = fields(cls)
        required = [f.name for f in all_fields if f.default is MISSING]
        missing = [name for name in required if name not in data]
        if missing:
            raise ValueError(f"Project data is missing required fields: {', '.join(missing)}")

        kwargs: Dict[str, Any] = {}
        for f in all_fields:
            if f.name not in data:
                continue
            value = data[f.name]
            if f.name == "categories":
                kwargs[f.name] = {str(k): float(v) for k, v in dict(value).items()}
            elif f.name in TEXT_FIELD_NAMES:
                kwargs[f.name] = str(value)
            else:
                kwargs[f.name] = float(value)
        return cls(**kwargs)
