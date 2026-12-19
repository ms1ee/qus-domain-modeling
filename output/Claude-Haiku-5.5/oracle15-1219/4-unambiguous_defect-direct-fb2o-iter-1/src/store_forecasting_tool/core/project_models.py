"""Project data model shared by all modules."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Business district (商圈) type aliases mapped to canonical keys.
CIRCLE_TYPE_ALIASES = {
    "office": "office",
    "office building": "office",
    "写字楼": "office",
    "commercial": "commercial",
    "commercial street": "commercial",
    "shopping": "commercial",
    "mall": "commercial",
    "商业街": "commercial",
    "residential": "residential",
    "community": "residential",
    "社区": "residential",
    "tourist": "tourist",
    "scenic": "tourist",
    "景区": "tourist",
    "campus": "campus",
    "school": "campus",
    "校园": "campus",
    "default": "default",
}


def normalize_circle_type(value: Any) -> str:
    """Map a free-text business district type to a canonical key."""
    key = str(value).strip().lower()
    return CIRCLE_TYPE_ALIASES.get(key, "default")


@dataclass
class Project:
    """A chain store project.

    categories: dict mapping category name -> ratio (ratios should sum to 1).
    platform_subsidy_rate, price_elasticity and category_influence_factor are
    optional simulation parameters with defaults 5%, 1.5 and 1.0.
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

    def to_dict(self) -> Dict[str, Any]:
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        data["categories"] = dict(self.categories)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        if "categories" in kwargs:
            kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ValueError(f"Invalid project data: {exc}") from exc
