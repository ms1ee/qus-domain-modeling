"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any

NUMERIC_FIELD_NAMES = (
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
TEXT_FIELD_NAMES = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A single store project.

    Rates are expressed as fractions (0.35 means 35%).
    ``categories`` maps category name to its share of the menu.
    ``subsidy_rate``, ``price_elasticity`` and ``category_influence_factor``
    are optional forecasting parameters with the PRD default values.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def __post_init__(self) -> None:
        for name in TEXT_FIELD_NAMES:
            setattr(self, name, str(getattr(self, name)).strip())
        for name in NUMERIC_FIELD_NAMES:
            setattr(self, name, float(getattr(self, name)))
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories).items()
            if str(key).strip()
        }

    def normalized_categories(self) -> dict[str, float]:
        """Return category shares that sum to 1 (negative values are ignored)."""
        positive = {k: max(v, 0.0) for k, v in self.categories.items()}
        total = sum(positive.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in positive.items()}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        names = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        return cls(**kwargs)
