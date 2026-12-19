"""Core data model describing one satellite store project."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any

STRING_FIELDS = ("name", "city", "area", "business_circle_type")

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

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def normalize_key(text: Any) -> str:
    """Normalize a free-text key (category, business circle type, header)."""
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


@dataclass
class Project:
    """All business parameters of a single satellite store.

    ``categories`` maps a category name to its proportion of the menu
    (ratios, ideally summing to 1.0).
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 0.0
    daily_customers: float = 0.0
    conversion_rate: float = 0.0
    ingredient_cost_ratio: float = 0.0
    packaging_cost_ratio: float = 0.0
    monthly_rent: float = 0.0
    monthly_labor_cost: float = 0.0
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, coercing types and ignoring unknown keys."""
        if "name" not in data or str(data.get("name", "")).strip() == "":
            raise ValueError("Project data must contain a non-empty 'name'.")
        known = {f.name for f in fields(cls)}
        kwargs: dict[str, Any] = {k: v for k, v in data.items() if k in known}

        for name in STRING_FIELDS:
            kwargs[name] = str(kwargs.get(name, "") or "")
        for name in NUMERIC_FIELDS:
            value = kwargs.get(name, 0.0)
            kwargs[name] = float(value) if value not in (None, "") else 0.0
        raw_categories = kwargs.get("categories") or {}
        if not isinstance(raw_categories, dict):
            raise ValueError("'categories' must be a mapping of name to ratio.")
        kwargs["categories"] = {str(k): float(v) for k, v in raw_categories.items()}
        return cls(**kwargs)
