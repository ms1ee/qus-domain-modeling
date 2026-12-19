"""Core data model describing a satellite store project."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Dict

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)

DEFAULT_NUMERIC_VALUES: Dict[str, float] = {
    "longitude": 113.0,
    "latitude": 23.0,
    "avg_item_price": 25.0,
    "daily_customers": 300.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 40000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.15,
    "platform_fee_rate": 0.05,
    "initial_investment": 300000.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}


@dataclass
class Project:
    """A single satellite store project.

    ``categories`` maps category name -> ratio (share of sales).
    ``city``, ``area`` (the region) and ``business_circle_type`` are strings.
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def normalized_categories(self) -> Dict[str, float]:
        """Return category ratios that are non-negative and sum to 1."""
        cleaned = {str(k): max(float(v), 0.0) for k, v in self.categories.items()}
        if not cleaned:
            return {"main": 1.0}
        total = sum(cleaned.values())
        if total <= 0:
            share = 1.0 / len(cleaned)
            return {k: share for k in cleaned}
        return {k: v / total for k, v in cleaned.items()}

    def to_dict(self) -> dict:
        """Serialize the project to a JSON-friendly dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Create a project from a dictionary (e.g. loaded JSON)."""
        names = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in names}
        for key in TEXT_FIELDS:
            if key in kwargs:
                kwargs[key] = str(kwargs[key])
        for key in NUMERIC_FIELDS:
            if key in kwargs:
                kwargs[key] = float(kwargs[key])
        categories = kwargs.get("categories") or {"main": 1.0}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(categories).items()}
        return cls(**kwargs)
