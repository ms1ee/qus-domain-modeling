"""Project data model used across the forecasting and analysis modules."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict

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
    """A single chain-restaurant store project.

    ``categories`` maps a category name to its share of the menu (a ratio).
    Ratios such as ``conversion_rate`` or ``ingredient_cost_ratio`` are
    expressed as fractions between 0 and 1.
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
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {
            str(key): float(value)
            for key, value in dict(self.categories or {}).items()
        }
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        data: Dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if item.name == "categories":
                value = dict(value)
            data[item.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        names = [item.name for item in fields(cls)]
        missing = [name for name in names if name not in data]
        if missing:
            raise ValueError(
                "Project data is missing fields: " + ", ".join(missing)
            )
        return cls(**{name: data[name] for name in names})
