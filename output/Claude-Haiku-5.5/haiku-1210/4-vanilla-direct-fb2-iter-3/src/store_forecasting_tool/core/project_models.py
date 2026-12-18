"""Project data model shared by all modules."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0


@dataclass
class Project:
    """A single store project.

    Ratio fields are fractions (0.3 means 30%).
    categories maps category name -> ratio of the category in the menu mix.
    """

    name: str = "New Store"
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        if "categories" in kwargs and kwargs["categories"] is not None:
            kwargs["categories"] = {
                str(k): float(v) for k, v in dict(kwargs["categories"]).items()
            }
        return cls(**kwargs)
