"""Data model describing a single store planning project."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, fields, replace
from typing import Any, Dict, Mapping

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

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
)

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


def default_categories() -> Dict[str, float]:
    """Default three-level category composition (ratios sum to 1)."""
    return {"main_meal": 0.5, "beverage": 0.3, "snack": 0.2}


def parse_ratio(text: str) -> float:
    """Parse a ratio such as ``0.3``, ``30%`` into a float fraction."""
    raw = str(text).strip()
    is_percent = raw.endswith("%")
    raw = raw.rstrip("%").strip()
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"'{text}' is not a valid ratio") from exc
    if is_percent:
        value /= 100.0
    return value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"main_meal:0.5,beverage:0.3"`` style category mixes."""
    result: Dict[str, float] = {}
    for part in re.split(r"[,;|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            key, value = part.split(":", 1)
        elif "=" in part:
            key, value = part.split("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        key = key.strip()
        if not key:
            raise ValueError(f"Empty category name in '{part}'")
        ratio = parse_ratio(value)
        if ratio < 0:
            raise ValueError(f"Category ratio for '{key}' must not be negative")
        result[key] = ratio
    if not result:
        raise ValueError("No category entries were found")
    return result


@dataclass
class Project:
    """All parameters required to evaluate one store.

    ``categories`` maps a category name to its share of the menu (ratios).
    """

    name: str = "new_store"
    city: str = ""
    area: str = ""
    business_circle_type: str = "commercial"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=default_categories)
    avg_item_price: float = 35.0
    daily_customers: float = 1200.0
    conversion_rate: float = 0.5
    ingredient_cost_ratio: float = 0.32
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 20000.0
    monthly_labor_cost: float = 45000.0
    monthly_marketing_cost: float = 6000.0
    commission_rate: float = 0.10
    platform_fee_rate: float = 0.03
    initial_investment: float = 500000.0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project into a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for key in TEXT_FIELDS:
            data[key] = str(getattr(self, key))
        for key in FLOAT_FIELDS:
            data[key] = float(getattr(self, key))
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs: Dict[str, Any] = {}
        for key in TEXT_FIELDS:
            if key in data and data[key] is not None and key in known:
                kwargs[key] = str(data[key])
        for key in FLOAT_FIELDS:
            if key in data and data[key] not in (None, ""):
                kwargs[key] = float(data[key])
        if "categories" in data and isinstance(data["categories"], Mapping):
            kwargs["categories"] = {str(k): float(v) for k, v in data["categories"].items()}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)

    def category_names(self) -> list:
        return list(self.categories.keys())
