"""Core data model for a satellite store project."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any, Dict

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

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

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A satellite store project with geographic, category and cost inputs."""

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = "commercial"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 30.0
    daily_customers: float = 300.0
    conversion_rate: float = 0.30
    ingredient_cost_ratio: float = 0.30
    packaging_cost_ratio: float = 0.05
    monthly_rent: float = 20000.0
    monthly_labor_cost: float = 30000.0
    monthly_marketing_cost: float = 5000.0
    commission_rate: float = 0.10
    platform_fee_rate: float = 0.05
    initial_investment: float = 500000.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    def copy(self) -> "Project":
        """Return a shallow-independent copy of the project."""
        return replace(self, categories=dict(self.categories))

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        if not data.get("name"):
            raise ValueError("Project data must contain a non-empty 'name'.")
        known = {f.name for f in fields(cls)}
        values = {k: v for k, v in data.items() if k in known}
        raw_categories = values.get("categories") or {}
        values["categories"] = {str(k): float(v) for k, v in dict(raw_categories).items()}
        return cls(**values)


def normalise_ratio(value: float) -> float:
    """Convert percentage-style numbers (e.g. 30) into fractions (0.30)."""
    if 1.0 < value <= 100.0:
        return value / 100.0
    return value


def parse_categories(text: str) -> Dict[str, float]:
    """Parse text such as ``"Dessert:0.2, Main:50%"`` into a category ratio dict."""
    result: Dict[str, float] = {}
    if not text:
        return result
    for chunk in re.split(r"[;,|]", str(text)):
        if ":" in chunk:
            name, value = chunk.split(":", 1)
        elif "=" in chunk:
            name, value = chunk.split("=", 1)
        else:
            continue
        name = name.strip()
        value = value.strip()
        if not name or not value:
            continue
        is_percent = value.endswith("%")
        number = float(value.rstrip("%").strip())
        if is_percent:
            number /= 100.0
        else:
            number = normalise_ratio(number)
        result[name] = number
    return result
