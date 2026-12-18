"""Data model for a satellite store project."""

from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DAYS_PER_MONTH = 30
MONTHS_PER_YEAR = 12
DEPRECIATION_MONTHS = 36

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
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
)


@dataclass
class Project:
    """A store project with location, category mix, and cost parameters.

    categories: mapping of category name -> share of the menu (ratio, e.g. 0.5).
    subsidy_rate, price_elasticity and category_influence are optional
    simulation parameters with defaults 5%, 1.5 and 1.0.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        for field_name in TEXT_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name)).strip())
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        if not isinstance(self.categories, dict):
            raise ValueError("categories must be a mapping of category name -> ratio")
        self.categories = {str(k).strip(): float(v) for k, v in self.categories.items()}

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. loaded JSON)."""
        if not isinstance(data, dict):
            raise ValueError("Project data must be a JSON object")
        required = [
            f.name
            for f in fields(cls)
            if f.default is MISSING and f.default_factory is MISSING
        ]
        missing = [name for name in required if name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)
