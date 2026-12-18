"""Project data model."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
    "category_influence",
)


@dataclass
class Project:
    """A single satellite store project.

    ``categories`` maps category name to its proportion of sales.
    The last three fields are adjustable simulation parameters that default to
    the values described in the PRD.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: Dict[str, float]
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
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def __post_init__(self) -> None:
        for name in TEXT_FIELDS:
            setattr(self, name, str(getattr(self, name)).strip())
        for name in NUMERIC_FIELDS:
            try:
                setattr(self, name, float(getattr(self, name)))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Field '{name}' must be a number") from exc
        if not isinstance(self.categories, dict):
            raise ValueError("categories must be a mapping of category name to ratio")
        cleaned: Dict[str, float] = {}
        for key, value in self.categories.items():
            try:
                cleaned[str(key).strip()] = float(value)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Category ratio for '{key}' must be a number") from exc
        self.categories = cleaned

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in known}
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ValueError(f"Invalid project data: {exc}") from exc
