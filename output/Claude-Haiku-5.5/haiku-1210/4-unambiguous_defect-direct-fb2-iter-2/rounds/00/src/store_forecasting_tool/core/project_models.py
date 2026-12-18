"""Core data model for a satellite store feasibility project."""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, asdict, dataclass, fields, replace
from typing import Any

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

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

STRING_FIELDS = ("name", "city", "area", "business_circle_type")


def normalize_key(text: Any) -> str:
    """Trim, lower-case and replace whitespace/hyphens with underscores."""
    return re.sub(r"[\s\-]+", "_", str(text).strip().lower())


def parse_categories(value: Any) -> dict[str, float]:
    """Accept a mapping or a JSON string and return {category name: ratio}."""
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return {}
        value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("categories must be a mapping of category name to ratio")
    result: dict[str, float] = {}
    for key, ratio in value.items():
        name = str(key).strip()
        if name:
            result[name] = float(ratio)
    return result


@dataclass
class Project:
    """A store feasibility project.

    Rates and conversion values are fractions (0.3 means 30%).
    Monetary values are in the local currency per month unless stated otherwise.
    The optional trailing fields are simulation parameters with defaults.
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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, converting types and checking required fields."""
        kwargs: dict[str, Any] = {}
        missing: list[str] = []
        for f in fields(cls):
            if f.name not in data or data[f.name] is None or data[f.name] == "":
                if f.default is MISSING and f.default_factory is MISSING:
                    missing.append(f.name)
                continue
            raw = data[f.name]
            if f.name == "categories":
                kwargs[f.name] = parse_categories(raw)
            elif f.name in NUMERIC_FIELDS:
                kwargs[f.name] = float(raw)
            else:
                kwargs[f.name] = str(raw).strip()
        if missing:
            raise ValueError("missing required field(s): " + ", ".join(missing))
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a modified copy of this project."""
        return replace(self, **changes)
