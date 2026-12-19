"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


@dataclass
class Project:
    """All business parameters describing one restaurant store project.

    Ratios are stored as fractions (0.35 means 35%).
    ``categories`` maps a category name to its share of the menu mix.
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
        """Return a JSON-serialisable dictionary representation."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a mapping, coercing field types."""
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in data:
                raise KeyError(f"Project data is missing field '{f.name}'")
            raw = data[f.name]
            if f.name == "categories":
                kwargs[f.name] = {str(k): float(v) for k, v in dict(raw).items()}
            elif f.name in TEXT_FIELDS:
                kwargs[f.name] = "" if raw is None else str(raw)
            else:
                kwargs[f.name] = float(raw)
        return cls(**kwargs)
