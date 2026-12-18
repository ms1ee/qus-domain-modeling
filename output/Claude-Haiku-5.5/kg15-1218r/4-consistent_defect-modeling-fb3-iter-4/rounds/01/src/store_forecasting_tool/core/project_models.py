"""Core data model describing a store project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping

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
)


@dataclass
class Project:
    """A store project: geography, category mix and key cost/volume parameters.

    ``categories`` maps a category name to its share of sales (ratio, 0..1).
    ``city``, ``area`` (the region) and ``business_circle_type`` are strings.
    Ratios such as ``conversion_rate`` or ``commission_rate`` are expressed as
    fractions (0.3 means 30%).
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
        for name in TEXT_FIELDS:
            setattr(self, name, str(getattr(self, name)).strip())
        for name in NUMERIC_FIELDS:
            setattr(self, name, float(getattr(self, name)))
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary produced by :meth:`to_dict`."""
        known = [item.name for item in fields(cls)]
        missing = [name for name in known if name not in data]
        if missing:
            raise ValueError("project data is missing fields: " + ", ".join(missing))
        return cls(**{name: data[name] for name in known})
