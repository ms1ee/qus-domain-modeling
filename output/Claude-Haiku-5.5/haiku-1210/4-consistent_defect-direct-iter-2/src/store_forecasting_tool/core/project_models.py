"""Data model and parsing helpers for satellite store projects."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict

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
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A satellite store project. Ratios are stored as fractions (0.3 == 30%)."""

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
        for name in TEXT_FIELDS:
            setattr(self, name, str(getattr(self, name) or "").strip())
        for name in NUMERIC_FIELDS:
            setattr(self, name, float(getattr(self, name)))
        self.categories = {
            str(key).strip(): float(value)
            for key, value in dict(self.categories or {}).items()
            if str(key).strip()
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        names = [item.name for item in fields(cls)]
        missing = [name for name in names if name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**{name: data[name] for name in names})


def parse_number(raw: Any) -> float:
    """Parse a number; a trailing '%' divides the value by 100."""
    text = str(raw).strip().replace(",", "")
    percent = text.endswith("%")
    if percent:
        text = text[:-1].strip()
    value = float(text)
    return value / 100.0 if percent else value


def to_ratio(raw: Any) -> float:
    """Parse a ratio. Accepts fractions (0.3), percents with '%' (30%) or bare percents (30)."""
    text = str(raw).strip()
    value = parse_number(text)
    if "%" not in text and 1.0 < value <= 100.0:
        value /= 100.0
    return value


def parse_category_text(text: Any) -> Dict[str, float]:
    """Parse category composition such as 'staple:0.4,drink:0.2' or a JSON object."""
    content = str(text or "").strip()
    if not content:
        return {}
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        data = None
    if isinstance(data, dict):
        return {str(k).strip(): to_ratio(v) for k, v in data.items() if str(k).strip()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;,]", content):
        part = part.strip()
        if not part:
            continue
        separator = ":" if ":" in part else "="
        if separator not in part:
            raise ValueError(f"Invalid category entry: {part!r}")
        name, _, value = part.partition(separator)
        name = name.strip()
        if name:
            result[name] = to_ratio(value)
    return result
