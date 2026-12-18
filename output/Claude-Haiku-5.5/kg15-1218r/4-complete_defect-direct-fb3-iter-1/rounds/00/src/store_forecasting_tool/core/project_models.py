"""Project data model for a satellite store."""

from __future__ import annotations

from dataclasses import dataclass, asdict, fields, replace
from typing import Any, Dict, Mapping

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
)

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """All business inputs describing one store project.

    Ratios (conversion_rate, ingredient_cost_ratio, packaging_cost_ratio,
    commission_rate, platform_fee_rate) are fractions between 0 and 1.
    Monetary values are in a single consistent currency unit.
    categories maps a category name to its share of the menu (ratio).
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

    def __post_init__(self) -> None:
        for attr in TEXT_FIELDS:
            setattr(self, attr, str(getattr(self, attr)).strip())
        for attr in NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary, raising ValueError on missing keys."""
        missing = [f.name for f in fields(cls) if f.name not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        return cls(**{f.name: data[f.name] for f in fields(cls)})

    def with_changes(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)
