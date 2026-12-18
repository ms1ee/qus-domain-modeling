"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any


@dataclass
class Project:
    """A single store project.

    ``categories`` maps category name -> ratio (share of the menu mix).
    """

    name: str = "unnamed_project"
    city: str = ""
    area: str = ""
    business_circle_type: str = "residential"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: dict = field(default_factory=dict)
    avg_item_price: float = 35.0
    daily_customers: float = 500.0
    conversion_rate: float = 0.30
    ingredient_cost_ratio: float = 0.30
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 30000.0
    monthly_labor_cost: float = 60000.0
    monthly_marketing_cost: float = 8000.0
    commission_rate: float = 0.02
    platform_fee_rate: float = 0.06
    initial_investment: float = 600000.0

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        if "categories" in kwargs and not isinstance(kwargs["categories"], dict):
            kwargs["categories"] = {}
        return cls(**kwargs)

    def normalized_categories(self) -> dict[str, float]:
        """Return category ratios rescaled so that they sum to 1."""
        positive = {k: float(v) for k, v in self.categories.items() if float(v) > 0}
        total = sum(positive.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in positive.items()}
