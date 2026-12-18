"""Project data model for a single store."""

from __future__ import annotations

from dataclasses import dataclass, fields, MISSING
from typing import Any, Dict, Mapping

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)
_STR_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """Business parameters of one store project.

    ``categories`` maps category name to its proportion of sales (ratio).
    ``platform_subsidy_rate``, ``price_elasticity`` and
    ``category_influence_factor`` are optional simulation parameters.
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

    def __post_init__(self) -> None:
        for field_name in _STR_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name)).strip())
        for field_name in _FLOAT_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories or {}).items()
        }

    def normalized_categories(self) -> Dict[str, float]:
        """Return category shares that sum to 1 (negative ratios count as 0)."""
        positive = {k: max(v, 0.0) for k, v in self.categories.items()}
        total = sum(positive.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in positive.items()}

    def to_dict(self) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for field_info in fields(self):
            value = getattr(self, field_info.name)
            result[field_info.name] = dict(value) if isinstance(value, dict) else value
        return result

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        known = {f.name: f for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        missing = [
            name
            for name, f in known.items()
            if name not in kwargs
            and f.default is MISSING
            and f.default_factory is MISSING  # type: ignore[misc]
        ]
        if missing:
            raise ValueError(f"Missing project fields: {', '.join(missing)}")
        return cls(**kwargs)


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse ``"Coffee:0.4; Tea=0.3, Snacks:0.3"`` into a category dict.

    Values above 1 are treated as percentages.
    """
    result: Dict[str, float] = {}
    if not text:
        return result
    normalized = text.replace(";", ",").replace("|", ",")
    for item in normalized.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            name, raw = item.split(":", 1)
        elif "=" in item:
            name, raw = item.split("=", 1)
        else:
            raise ValueError(f"Invalid category entry: {item!r}")
        raw = raw.strip().rstrip("%")
        value = float(raw)
        if value > 1:
            value /= 100.0
        result[name.strip()] = value
    return result
