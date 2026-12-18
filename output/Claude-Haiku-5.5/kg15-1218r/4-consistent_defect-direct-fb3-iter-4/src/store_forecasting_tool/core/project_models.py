"""Project data model."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Dict


@dataclass
class Project:
    """A store project. ``categories`` maps category name -> ratio (sums to ~1)."""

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
    # Optional simulation parameters
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if "categories" in kwargs:
            kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        return cls(**kwargs)


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse 'main:0.5,side:0.3,beverage:0.2' into a dict. Raises ValueError."""
    result: Dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        name, value = part.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError("Category name must not be empty")
        ratio_text = value.strip()
        ratio = float(ratio_text[:-1]) / 100.0 if ratio_text.endswith("%") else float(ratio_text)
        result[name] = ratio
    if not result:
        raise ValueError("At least one category is required")
    return result
