"""Project data model for the store business planning system."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from typing import Any, Dict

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class Project:
    """Business planning inputs for one satellite store project.

    ``categories`` maps category name -> proportion (ratio of sales mix).
    ``platform_subsidy_rate``, ``price_elasticity`` and
    ``category_influence_factor`` are adjustable forecasting levers.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float] = field(default_factory=dict)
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
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0
    project_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    file_path: str = ""
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        for key in NUMERIC_FIELDS:
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = float(kwargs[key])
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs.get("categories") or {}).items()
        }
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some attributes replaced."""
        return replace(self, **changes)

    def normalized_categories(self) -> Dict[str, float]:
        """Return category proportions scaled to sum to 1 (empty if none)."""
        positive = {k: float(v) for k, v in self.categories.items() if float(v) > 0}
        total = sum(positive.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in positive.items()}
