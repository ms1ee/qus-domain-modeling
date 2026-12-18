"""Data model for a chain-restaurant store planning project.

Ratios are stored as fractions (0.30 means 30%). Monetary values are expressed
in the local currency.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any, Dict

_FLOAT_FIELDS = (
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
    """A store project. ``categories`` maps category name to its ratio (0..1)."""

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
    forecast_settings: Dict[str, float] = field(default_factory=dict)

    def setting(self, key: str, default: float) -> float:
        """Return a forecast setting as float, falling back to ``default``."""
        value = self.forecast_settings.get(key, default)
        try:
            return float(value)
        except (TypeError, ValueError):
            return float(default)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, dict):
                value = dict(value)
            data[item.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        names = {item.name for item in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        for key in _FLOAT_FIELDS:
            if key in kwargs:
                kwargs[key] = float(kwargs[key])
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs.get("categories", {})).items()
        }
        kwargs["forecast_settings"] = {
            str(k): float(v)
            for k, v in dict(kwargs.get("forecast_settings", {}) or {}).items()
        }
        return cls(**kwargs)
