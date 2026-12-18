"""Project data model shared by all modules."""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, dataclass, field, fields
from typing import Any, Dict

# Numeric fields that are stored as floats.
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

# Textual fields.
STRING_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain-store project: location, categories, prices and cost parameters.

    Ratio fields (conversion_rate, *_ratio, *_rate) are fractions in [0, 1].
    categories maps category name -> ratio (ideally summing to 1).
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    avg_item_price: float
    daily_customers: float
    conversion_rate: float
    ingredient_cost_ratio: float
    packaging_cost_ratio: float
    monthly_rent: float
    monthly_labor_cost: float
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a Project from a dictionary (e.g. loaded JSON)."""
        names = {f.name for f in fields(cls)}
        required = [
            f.name
            for f in fields(cls)
            if f.default is MISSING and f.default_factory is MISSING  # type: ignore[misc]
        ]
        kwargs = {key: value for key, value in data.items() if key in names}
        missing = [key for key in required if key not in kwargs]
        if missing:
            raise ValueError("Project data is missing fields: " + ", ".join(missing))
        for key in NUMERIC_FIELDS:
            if key in kwargs:
                kwargs[key] = float(kwargs[key])
        for key in STRING_FIELDS:
            if key in kwargs:
                kwargs[key] = str(kwargs[key])
        raw_categories = kwargs.get("categories") or {}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(raw_categories).items()}
        return cls(**kwargs)


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse a category mix such as ``"main:0.5,side:0.2,drink:0.3"``.

    Accepts separators ``,``, ``;`` or ``|`` and ``:`` or ``=``.
    A JSON object string (starting with ``{``) is also accepted.
    Values may be given as fractions or with a trailing ``%``.
    """
    text = str(text).strip()
    if not text:
        return {}
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k): float(v) for k, v in data.items()}

    result: Dict[str, float] = {}
    for part in re.split(r"[;|,]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2 or not pieces[0].strip():
            raise ValueError(f"Invalid category entry {part!r}; use the form name:ratio")
        value_text = pieces[1].strip()
        if value_text.endswith("%"):
            value = float(value_text[:-1]) / 100.0
        else:
            value = float(value_text)
        result[pieces[0].strip()] = value
    return result
