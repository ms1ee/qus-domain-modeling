"""Project data model.

Field order of the Project dataclass is the input order used by the CLI and by
the "key profitability factors" listing in reports.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict, fields
from pathlib import Path
from typing import Any

# <task root>/src/data/projects
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"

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


@dataclass
class Project:
    """A chain-store candidate project with its business and cost parameters."""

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

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a Project from a dictionary, raising ValueError on bad data."""
        if not isinstance(data, dict):
            raise ValueError("Project data must be a JSON object.")
        missing = [f.name for f in fields(cls) if f.name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        values: dict[str, Any] = {}
        for f in fields(cls):
            value = data[f.name]
            if f.name in NUMERIC_FIELDS:
                value = float(value)
            elif f.name == "categories":
                if not isinstance(value, dict):
                    raise ValueError("categories must be an object of name: ratio.")
                value = {str(k): float(v) for k, v in value.items()}
            else:
                value = str(value)
            values[f.name] = value
        return cls(**values)


FIELD_ORDER: tuple[str, ...] = tuple(f.name for f in fields(Project))
