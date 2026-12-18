"""Domain models used by the store forecasting tool."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any, Dict

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

# Fields that are not part of the JSON payload body (handled explicitly).
_NON_SERIALIZED_FIELDS = ("file_path", "created_at", "last_modified_at")


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse a category string such as ``"main:0.5,drink:0.2,snack:0.3"``.

    Raises ValueError on malformed input or when no category is supplied.
    """
    categories: Dict[str, float] = {}
    for chunk in str(text).replace(";", ",").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" in chunk:
            name, ratio_text = chunk.rsplit(":", 1)
        elif "=" in chunk:
            name, ratio_text = chunk.rsplit("=", 1)
        else:
            raise ValueError(f"invalid category entry '{chunk}', expected name:ratio")
        name = name.strip()
        ratio_text = ratio_text.strip()
        if not name:
            raise ValueError(f"category name missing in '{chunk}'")
        if ratio_text.endswith("%"):
            value = float(ratio_text[:-1].strip()) / 100.0
        else:
            value = float(ratio_text)
        categories[name] = value
    if not categories:
        raise ValueError("no category proportions were given")
    return categories


@dataclass
class Project:
    """A store project: location, category mix, operating and cost parameters.

    Monetary values are floats (currency units per period), rates are fractions
    in [0, 1] unless noted otherwise.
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
    file_path: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    last_modified_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for f in fields(self):
            if f.name in _NON_SERIALIZED_FIELDS:
                continue
            data[f.name] = getattr(self, f.name)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        data["created_at"] = self.created_at.isoformat(timespec="seconds")
        data["last_modified_at"] = self.last_modified_at.isoformat(timespec="seconds")
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            if f.name == "file_path":
                continue
            if f.name in ("created_at", "last_modified_at"):
                if data.get(f.name):
                    kwargs[f.name] = datetime.fromisoformat(str(data[f.name]))
                continue
            if f.name in data:
                kwargs[f.name] = data[f.name]
        if "categories" in kwargs:
            kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs["categories"]).items()}
        try:
            return cls(**kwargs)
        except TypeError as exc:
            raise ValueError(f"invalid project data: {exc}") from exc
