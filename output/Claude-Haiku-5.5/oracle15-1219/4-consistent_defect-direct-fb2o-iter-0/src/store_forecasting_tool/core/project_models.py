"""Project data model used throughout the forecasting system."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0


@dataclass
class Project:
    """A single satellite store project.

    Ratio fields (conversion_rate, *_cost_ratio, commission_rate,
    platform_fee_rate, platform_subsidy_rate) are expressed as decimals (0.35 = 35%).
    ``categories`` maps a category name to its share of the menu (three-level
    category proportions, shares should sum to 1).
    ``daily_customers`` is the baseline daily passing traffic (exposure base);
    ``conversion_rate`` is the baseline in-store conversion rate.
    """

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
    platform_subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        names = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        if "categories" in kwargs and kwargs["categories"] is not None:
            kwargs["categories"] = {
                str(k): float(v) for k, v in dict(kwargs["categories"]).items()
            }
        return cls(**kwargs)
