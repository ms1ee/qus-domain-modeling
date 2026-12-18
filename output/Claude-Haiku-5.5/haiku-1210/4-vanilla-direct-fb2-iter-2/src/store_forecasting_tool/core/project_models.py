"""Data model for a satellite store project."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

STRING_FIELDS = ("name", "city", "area", "business_circle_type")
FLOAT_FIELDS = (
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


@dataclass
class Project:
    """A satellite store project.

    Ratios are expressed as fractions (0.35 means 35%).
    ``categories`` maps a category name to its share of the menu mix.
    ``subsidy_rate``, ``price_elasticity`` and ``category_influence_factor`` are
    optional simulation parameters with defaults 5%, 1.5 and 1.0.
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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        for field_name in STRING_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name)).strip())
        for field_name in FLOAT_FIELDS:
            value = getattr(self, field_name)
            try:
                setattr(self, field_name, float(value))
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Field '{field_name}' must be numeric, got {value!r}"
                ) from exc
        if not isinstance(self.categories, dict):
            raise ValueError("'categories' must be a mapping of category name to ratio")
        converted: Dict[str, float] = {}
        for key, value in self.categories.items():
            try:
                converted[str(key).strip()] = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Category '{key}' ratio must be numeric, got {value!r}"
                ) from exc
        self.categories = converted

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        required = {
            f.name
            for f in dataclasses.fields(cls)
            if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
        }
        missing = sorted(required - set(kwargs))
        if missing:
            raise ValueError(f"Missing required project fields: {', '.join(missing)}")
        return cls(**kwargs)
