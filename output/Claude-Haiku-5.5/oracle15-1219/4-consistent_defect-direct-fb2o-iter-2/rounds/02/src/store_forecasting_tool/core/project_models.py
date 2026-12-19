"""Data model describing a satellite store project."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

# Order in which parameters are entered (also used for the report's key factor listing).
PARAMETER_ORDER = (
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

# Factors that are perturbed during sensitivity analysis.
SENSITIVITY_FACTORS = PARAMETER_ORDER + ("subsidy_rate", "price_elasticity", "category_influence")

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# Equipment depreciation horizon in months.
DEPRECIATION_MONTHS = 36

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
    """A satellite store project. Rates and ratios are stored as fractions (0.35 = 35%)."""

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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.categories = {str(k): float(v) for k, v in dict(self.categories or {}).items()}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})
