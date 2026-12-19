"""Project data model and category parsing helpers."""

from __future__ import annotations

from dataclasses import dataclass, asdict, fields
from typing import Any, Dict


@dataclass
class Project:
    """A single store project with location, category mix and cost parameters.

    Ratios (conversion_rate, *_cost_ratio, commission_rate, platform_fee_rate)
    are expressed as decimals between 0 and 1.
    Monetary values are expressed in the operating currency.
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
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        known = {f.name for f in fields(cls)}
        kwargs = {key: data[key] for key in known if key in data}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs.get("categories", {})).items()}
        return cls(**kwargs)


def parse_user_number(text: str) -> float:
    """Parse a number; a trailing '%' divides the value by 100.

    Raises ValueError when the text is not a valid number.
    """
    cleaned = str(text).strip()
    if not cleaned:
        raise ValueError("empty value")
    is_percent = cleaned.endswith("%")
    cleaned = cleaned.rstrip("%").replace(",", "").strip()
    value = float(cleaned)
    return value / 100.0 if is_percent else value


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse a category mix such as ``main:0.6,drink:0.2,dessert:20%``.

    Pairs may be separated by ',' or ';'. Values greater than 1 are treated as
    percentages (60 -> 0.6). Raises ValueError on malformed input.
    """
    result: Dict[str, float] = {}
    normalized = str(text).replace(";", ",")
    for part in normalized.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"category '{part}' must look like name:ratio")
        name, raw_value = part.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError(f"category name missing in '{part}'")
        try:
            value = parse_user_number(raw_value)
        except ValueError as exc:
            raise ValueError(f"invalid ratio for category '{name}'") from exc
        if value > 1.0:
            value = value / 100.0
        if value < 0:
            raise ValueError(f"ratio for category '{name}' must not be negative")
        result[name] = value
    if not result:
        raise ValueError("at least one category is required")
    return result
