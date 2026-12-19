"""Core project data model for a satellite store."""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from datetime import datetime
from typing import Any, Dict, Optional

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DEFAULT_OPERATING_DAYS = 30
DEPRECIATION_YEARS = 5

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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Project:
    """A store project holding location, category, price and cost parameters.

    ``categories`` maps a category name to its proportion of sales (ratio).
    Rate-type fields (conversion, cost ratios, commission, subsidy) are ratios
    in the range 0..1. Monetary fields are in CNY.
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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    operating_days: int = DEFAULT_OPERATING_DAYS
    created_at: str = field(default_factory=_now_iso)
    last_saved_at: Optional[str] = None
    file_path: Optional[str] = None

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for attr in NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        self.operating_days = int(self.operating_days)
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some attributes replaced."""
        values: Dict[str, Any] = {"categories": dict(self.categories)}
        values.update(changes)
        return replace(self, **values)
