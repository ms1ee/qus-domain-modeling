"""Data model for a satellite store project."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Dict, Mapping

DEFAULT_CATEGORIES: Dict[str, float] = {
    "main_dish": 0.50,
    "side_dish": 0.30,
    "beverage": 0.20,
}


def normalize_categories(categories: Mapping[str, float] | None) -> Dict[str, float]:
    """Return category shares that are positive and sum to 1.

    Invalid or non-positive entries are discarded. If nothing usable remains,
    all demand is assigned to a single ``main_dish`` category.
    """
    cleaned: Dict[str, float] = {}
    for key, value in (categories or {}).items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if number > 0:
            cleaned[str(key).strip()] = number
    total = sum(cleaned.values())
    if not cleaned or total <= 0:
        return {"main_dish": 1.0}
    return {key: value / total for key, value in cleaned.items()}


@dataclass
class Project:
    """A satellite (chain) store project.

    ``categories`` maps category name to its ratio (share of the menu/order mix).
    Ratio fields (conversion, cost ratios, commission, fees, subsidy) are fractions,
    e.g. 0.05 means 5%.
    """

    name: str = "unnamed_project"
    city: str = ""
    area: str = ""
    business_circle_type: str = "residential"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_CATEGORIES))
    avg_item_price: float = 30.0
    daily_customers: float = 800.0
    conversion_rate: float = 0.30
    ingredient_cost_ratio: float = 0.32
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 30000.0
    monthly_labor_cost: float = 60000.0
    monthly_marketing_cost: float = 8000.0
    commission_rate: float = 0.06
    platform_fee_rate: float = 0.06
    initial_investment: float = 800000.0
    # Extended parameters with defaults required by the PRD.
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def category_shares(self) -> Dict[str, float]:
        """Normalized category shares of this project."""
        return normalize_categories(self.categories)

    def to_dict(self) -> dict:
        """Serialize to a plain dictionary (JSON friendly)."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {item.name for item in fields(cls)}
        kwargs = {key: value for key, value in dict(data).items() if key in known}
        if "categories" in kwargs and not kwargs["categories"]:
            kwargs["categories"] = dict(DEFAULT_CATEGORIES)
        return cls(**kwargs)
