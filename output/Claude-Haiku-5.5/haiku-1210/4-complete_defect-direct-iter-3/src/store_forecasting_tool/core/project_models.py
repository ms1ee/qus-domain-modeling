"""Project data model and parsing helpers."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Mapping


def parse_number(text: Any) -> float:
    """Parse a number. Accepts plain numbers, thousands separators and percentages ("32%" -> 0.32)."""
    if isinstance(text, bool):
        raise ValueError(f"Not a number: {text!r}")
    if isinstance(text, (int, float)):
        return float(text)
    raw = str(text).strip().replace(",", "")
    if raw == "":
        raise ValueError("Empty value where a number is required")
    is_percent = raw.endswith("%")
    if is_percent:
        raw = raw[:-1].strip()
    number = float(raw)
    return number / 100.0 if is_percent else number


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse category ratios such as 'Rice:0.4, Noodles:0.3, Drinks:30%' or a JSON object."""
    text = (text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        data = json.loads(text)
        return {str(k).strip(): parse_number(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[;,|]", text):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        name = name.strip()
        if not name:
            raise ValueError(f"Missing category name in '{part}'")
        result[name] = parse_number(value)
    return result


@dataclass
class Project:
    """Store project parameters.

    Required fields follow the interface definition; the last three are optional
    forecasting parameters with their default values.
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
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence: float = 1.0

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for attr in (
            "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
            "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost",
            "monthly_marketing_cost", "commission_rate", "platform_fee_rate", "initial_investment",
            "platform_subsidy_rate", "price_elasticity", "category_influence",
        ):
            setattr(self, attr, float(getattr(self, attr)))
        self.categories = {str(k).strip(): float(v) for k, v in dict(self.categories or {}).items()}

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        return cls(**kwargs)
