"""Project data model for a chain restaurant store."""

from __future__ import annotations

from dataclasses import dataclass, fields, replace
from typing import Any, Dict, Mapping

# Numeric attributes stored as floats on a Project.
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

# Parameters whose impact on profit is measured by the sensitivity analysis,
# listed in the order in which they are entered.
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
)


@dataclass
class Project:
    """A store business project.

    ``categories`` maps a category name to its share of the menu (0..1).
    Rate fields (conversion_rate, *_ratio, *_rate) are fractions (0..1).
    Monetary fields are in CNY.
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

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for field_name in NUMERIC_FIELDS:
            setattr(self, field_name, float(getattr(self, field_name)))
        self.categories = {
            str(key).strip(): float(value) for key, value in dict(self.categories).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project attributes."""
        data: Dict[str, Any] = {f.name: getattr(self, f.name) for f in fields(self)}
        data["categories"] = dict(self.categories)
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a Project from a dictionary (extra keys are ignored)."""
        names = [f.name for f in fields(cls)]
        kwargs = {key: data[key] for key in names if key in data}
        missing = [key for key in names if key not in kwargs]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**kwargs)

    def with_changes(self, **changes: Any) -> "Project":
        """Return a copy of this project with some attributes replaced."""
        return replace(self, **changes)
