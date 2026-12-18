"""Project data model."""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping

_STRING_FIELDS = {"name", "city", "area", "business_circle_type"}


@dataclass
class Project:
    """A single store project.

    ``area`` is the region; ``categories`` maps category name to its share ratio.
    Ratio fields are decimals (0.05 means 5%).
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

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: Dict[str, Any] = {}
        for n in names:
            value = data[n]
            if n == "categories":
                kwargs[n] = {str(k): float(v) for k, v in dict(value).items()}
            elif n in _STRING_FIELDS:
                kwargs[n] = str(value)
            else:
                kwargs[n] = float(value)
        return cls(**kwargs)
