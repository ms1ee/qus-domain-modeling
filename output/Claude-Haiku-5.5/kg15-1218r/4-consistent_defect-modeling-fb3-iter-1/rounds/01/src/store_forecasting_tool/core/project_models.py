"""Data models for store business planning projects."""
from __future__ import annotations

from dataclasses import dataclass, field, fields, asdict
from typing import Any, Dict

# Parameters that are perturbed in sensitivity analysis, in data entry order.
SENSITIVITY_PARAMETERS = (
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

# Fields expressed as a ratio between 0 and 1.
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

# Numeric (float) fields of the project.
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
    """A store feasibility project.

    Attributes:
        name: store / project name.
        city: city of the store.
        area: region of the store.
        business_circle_type: business district type (e.g. commercial, office).
        longitude: longitude coordinate.
        latitude: latitude coordinate.
        categories: mapping of category name to its proportion of sales.
        avg_item_price: average item price before platform subsidy (CNY).
        daily_customers: daily exposure (passing) customers.
        conversion_rate: order conversion rate (0-1).
        ingredient_cost_ratio: ingredient cost as a share of price.
        packaging_cost_ratio: packaging cost as a share of price.
        monthly_rent: monthly rent (CNY).
        monthly_labor_cost: monthly core personnel labor cost (CNY).
        monthly_marketing_cost: monthly promotion expense (CNY).
        commission_rate: sales commission rate (0-1).
        platform_fee_rate: delivery platform fee rate (0-1).
        initial_investment: initial capital investment (CNY).
    """

    name: str = "New Store"
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 35.0
    daily_customers: float = 900.0
    conversion_rate: float = 0.60
    ingredient_cost_ratio: float = 0.30
    packaging_cost_ratio: float = 0.03
    monthly_rent: float = 25000.0
    monthly_labor_cost: float = 40000.0
    monthly_marketing_cost: float = 6000.0
    commission_rate: float = 0.02
    platform_fee_rate: float = 0.15
    initial_investment: float = 300000.0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        for key in NUMERIC_FIELDS:
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = float(kwargs[key])
        if "categories" in kwargs:
            raw = kwargs["categories"] or {}
            kwargs["categories"] = {str(k): float(v) for k, v in raw.items()}
        for key in ("name", "city", "area", "business_circle_type"):
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = str(kwargs[key])
        return cls(**kwargs)
