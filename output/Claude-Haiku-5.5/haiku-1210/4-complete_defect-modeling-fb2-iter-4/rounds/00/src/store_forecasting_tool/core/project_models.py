"""Project data model of the store forecasting tool."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Dict, Tuple

NUMERIC_FIELDS: Tuple[str, ...] = (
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

TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A single chain store project.

    ``categories`` maps the category name (three-level category composition)
    to its proportion of the menu. Proportions are normalized to sum to 1
    when used by the analysis modules.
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

    def normalized_categories(self) -> Dict[str, float]:
        """Return category proportions normalized to sum to 1 (non-negative)."""
        cleaned = {str(k): max(0.0, float(v)) for k, v in self.categories.items()}
        total = sum(cleaned.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in cleaned.items()}

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project into a JSON-compatible dictionary."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")

        kwargs: Dict[str, Any] = {}
        for name in names:
            value = data[name]
            if name == "categories":
                kwargs[name] = {str(k): float(v) for k, v in dict(value or {}).items()}
            elif name in NUMERIC_FIELDS:
                kwargs[name] = float(value)
            else:
                kwargs[name] = "" if value is None else str(value)
        return cls(**kwargs)
