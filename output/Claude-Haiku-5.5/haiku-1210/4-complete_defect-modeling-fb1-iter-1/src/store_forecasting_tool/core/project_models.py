"""Project domain model for a single chain-store planning project."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from datetime import datetime
from typing import Any, Dict, List, Optional

from .validation import check_range

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5

_NUMERIC_FIELDS = (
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
    "subsidy_rate",
    "price_elasticity",
)


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"Rice=0.5,Noodles=0.3"`` or a JSON object into a name->value dict."""
    text = (text or "").strip()
    if not text:
        return {}
    if text.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON for categories: {exc}") from exc
        try:
            return {str(k).strip(): float(v) for k, v in data.items()}
        except (TypeError, ValueError) as exc:
            raise ValueError("category values must be numbers") from exc

    result: Dict[str, float] = {}
    for chunk in re.split(r"[;,]", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = re.split(r"[=:]", chunk, maxsplit=1)
        if len(parts) != 2:
            raise ValueError(f"invalid category entry '{chunk}', expected name=ratio")
        name = parts[0].strip()
        if not name:
            raise ValueError(f"category name missing in '{chunk}'")
        try:
            result[name] = float(parts[1].strip())
        except ValueError as exc:
            raise ValueError(f"category ratio is not a number in '{chunk}'") from exc
    return result


@dataclass
class Project:
    """A store planning project. Ratios and rates are fractions (0.35 = 35%)."""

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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: Dict[str, float] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    last_modified_at: datetime = field(default_factory=datetime.now)
    file_path: Optional[str] = None

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        self.categories = {str(k).strip(): float(v) for k, v in dict(self.categories or {}).items()}
        self.category_influence = {
            str(k).strip(): float(v) for k, v in dict(self.category_influence or {}).items()
        }
        for attr in _NUMERIC_FIELDS:
            setattr(self, attr, float(getattr(self, attr)))
        errors = self.range_errors()
        if errors:
            raise ValueError("; ".join(errors))

    def range_errors(self) -> List[str]:
        """Return all hard validation errors of this project."""
        errors: List[str] = []
        if not self.name:
            errors.append("project name must not be empty")
        if any(ch in self.name for ch in '/\\:*?"<>|'):
            errors.append("project name contains characters that are not allowed in file names")
        for attr in _NUMERIC_FIELDS:
            problem = check_range(attr, getattr(self, attr))
            if problem:
                errors.append(problem)
        if not self.categories:
            errors.append("at least one category is required")
        for category, ratio in self.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"category '{category}' proportion {ratio:g} must be between 0 and 1")
        for category, factor in self.category_influence.items():
            if factor < 0:
                errors.append(f"influence factor of category '{category}' must be non-negative")
        return errors

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, datetime):
                value = value.isoformat()
            data[item.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary produced by :meth:`to_dict`."""
        names = {item.name for item in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        for key in ("created_at", "last_modified_at"):
            if isinstance(kwargs.get(key), str):
                kwargs[key] = datetime.fromisoformat(kwargs[key])
        return cls(**kwargs)
