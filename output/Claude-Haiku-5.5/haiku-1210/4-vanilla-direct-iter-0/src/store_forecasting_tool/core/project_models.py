"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from typing import Any, Dict

STRING_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain-store project: location, categories and cost parameters."""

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

    def with_changes(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary (e.g. parsed JSON)."""
        kwargs: Dict[str, Any] = {}
        missing = []
        for field_info in fields(cls):
            name = field_info.name
            if name not in data:
                missing.append(name)
                continue
            value = data[name]
            if name == "categories":
                if not isinstance(value, dict):
                    raise ValueError("'categories' must be a mapping of name to ratio.")
                kwargs[name] = {str(k): float(v) for k, v in value.items()}
            elif name in STRING_FIELDS:
                kwargs[name] = str(value)
            else:
                kwargs[name] = float(value)
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**kwargs)
