"""Store project data model."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def normalize_key(text: Any) -> str:
    """Normalise a free-text label into a lowercase snake_case key."""
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


@dataclass
class Project:
    """A chain-store project.

    Ratio fields (conversion_rate, *_cost_ratio, commission_rate,
    platform_fee_rate) are stored as fractions, e.g. 0.3 means 30%.
    ``categories`` maps a category name to its share of orders (fractions).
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

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in data:
                raise KeyError(f"Missing project field: {f.name}")
            raw = data[f.name]
            if f.name in TEXT_FIELDS:
                kwargs[f.name] = str(raw).strip()
            elif f.name == "categories":
                if not isinstance(raw, dict):
                    raise ValueError("categories must be a mapping of name to ratio")
                kwargs[f.name] = {str(k): float(v) for k, v in raw.items()}
            else:
                kwargs[f.name] = float(raw)
        return cls(**kwargs)
