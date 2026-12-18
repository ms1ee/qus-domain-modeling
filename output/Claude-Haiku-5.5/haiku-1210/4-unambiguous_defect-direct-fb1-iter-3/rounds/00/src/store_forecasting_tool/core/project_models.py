"""Project data model and shared default values."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

STRING_FIELDS = ("city", "area", "business_circle_type")

DEFAULT_PROJECT_VALUES: Dict[str, Any] = {
    "city": "",
    "area": "",
    "business_circle_type": "commercial",
    "longitude": 121.47,
    "latitude": 31.23,
    "avg_item_price": 35.0,
    "daily_customers": 1500.0,
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.05,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 90000.0,
    "monthly_marketing_cost": 15000.0,
    "commission_rate": 0.0,
    "platform_fee_rate": 0.06,
    "initial_investment": 500000.0,
    "platform_subsidy_rate": DEFAULT_PLATFORM_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}

DEFAULT_CATEGORIES: Dict[str, float] = {"Main dishes": 0.5, "Sides": 0.3, "Drinks": 0.2}


def normalize_categories(categories: Mapping[str, Any]) -> Dict[str, float]:
    """Return category ratios scaled so that they sum to 1 (empty dict if no weight)."""
    cleaned: Dict[str, float] = {}
    for key, value in categories.items():
        name = str(key).strip()
        if not name:
            continue
        cleaned[name] = max(0.0, float(value))
    total = sum(cleaned.values())
    if total <= 0:
        return {}
    return {name: value / total for name, value in cleaned.items()}


@dataclass
class Project:
    """A chain store project with location, category, cost and investment parameters."""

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
        """Serialize the project to a plain dictionary."""
        data = asdict(self)
        data["categories"] = dict(self.categories)
        return data

    def to_json(self) -> str:
        """Serialize the project to an indented JSON string."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary, filling missing optional values with defaults."""
        known = {f.name for f in fields(cls)}
        given = {key: value for key, value in data.items() if key in known}
        if "name" not in given:
            raise KeyError("Project data must contain a 'name' field.")
        merged: Dict[str, Any] = dict(DEFAULT_PROJECT_VALUES)
        merged.update(given)
        for key in DEFAULT_PROJECT_VALUES:
            if key not in STRING_FIELDS:
                merged[key] = float(merged[key])
        for key in STRING_FIELDS:
            merged[key] = str(merged[key])
        categories = given.get("categories") or DEFAULT_CATEGORIES
        merged["categories"] = normalize_categories(categories) or dict(DEFAULT_CATEGORIES)
        merged["name"] = str(merged["name"])
        return cls(**merged)
