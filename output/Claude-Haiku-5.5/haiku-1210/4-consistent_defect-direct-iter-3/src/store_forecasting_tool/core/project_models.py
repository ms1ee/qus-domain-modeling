"""Data model for a satellite store project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DEFAULT_DEPRECIATION_MONTHS = 36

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

# Fields expressed as rates; values given as e.g. 35 (meaning 35%) are auto-converted on import.
RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)


@dataclass
class Project:
    """A satellite store business project.

    ``categories`` maps category name -> ratio (shares; normalized internally).
    ``daily_customers`` is the daily passing-traffic exposure base;
    ``conversion_rate`` is the in-store conversion rate.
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    depreciation_months: int = DEFAULT_DEPRECIATION_MONTHS

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {str(k).strip(): float(v) for k, v in dict(self.categories).items()}
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.depreciation_months = int(self.depreciation_months)

    def normalized_categories(self) -> Dict[str, float]:
        """Return category shares that sum to 1.0 (equal shares if all weights are zero)."""
        if not self.categories:
            return {}
        weights = {k: max(float(v), 0.0) for k, v in self.categories.items()}
        total = sum(weights.values())
        if total <= 0:
            equal = 1.0 / len(weights)
            return {k: equal for k in weights}
        return {k: w / total for k, w in weights.items()}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        return cls(**kwargs)
