"""Domain model for a satellite store project."""
from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Dict

# Numeric fields of a project (everything except text fields and categories).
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
    """A store project with geographic, category and cost inputs.

    ``categories`` maps a category name to its proportion (0-1).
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
        """Serialize the project into a JSON-friendly dictionary."""
        result: Dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            result[item.name] = dict(value) if isinstance(value, dict) else value
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by ``to_dict``."""
        names = [item.name for item in fields(cls)]
        missing = [name for name in names if name not in data]
        if missing:
            raise ValueError(f"Missing project fields: {', '.join(missing)}")
        return cls(**{name: data[name] for name in names})
