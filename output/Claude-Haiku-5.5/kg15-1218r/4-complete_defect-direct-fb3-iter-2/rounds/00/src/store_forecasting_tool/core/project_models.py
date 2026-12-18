"""Data model for a store planning project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Dict, Mapping

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_DEPRECIATION_YEARS = 5.0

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
    "equipment_depreciation_years",
)

OPTIONAL_NUMERIC_FIELDS = (
    "subsidy_rate",
    "price_elasticity",
    "category_influence",
    "equipment_depreciation_years",
)

RATE_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "subsidy_rate",
)


def _to_float(field_name: str, value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Field '{field_name}' must be numeric, got {value!r}.") from None


@dataclass
class Project:
    """A chain-store project: location, category mix, prices, costs and parameters.

    ``categories`` maps a category name to its proportion of sales (ratios).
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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE
    equipment_depreciation_years: float = DEFAULT_DEPRECIATION_YEARS

    def __post_init__(self) -> None:
        if not isinstance(self.categories, Mapping):
            raise ValueError("categories must be a mapping of category name to ratio.")
        for field_name in TEXT_FIELDS:
            value = getattr(self, field_name)
            setattr(self, field_name, "" if value is None else str(value).strip())
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, _to_float(field_name, getattr(self, field_name)))
        self.categories = {
            str(key).strip(): _to_float("categories", value)
            for key, value in self.categories.items()
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in data.items() if key in known})

    def with_changes(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)
