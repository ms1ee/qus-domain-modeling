"""Project data model shared by all modules of the forecasting tool."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, Mapping

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

FLOAT_FIELDS = (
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
    "category_influence_factor",
)


def to_float(value: Any, default: float = 0.0) -> float:
    """Convert a value to float. Strings may use thousands separators or a trailing '%'.

    Raises ValueError if a non-empty string cannot be parsed.
    """
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if text == "":
            return default
        if text.endswith("%"):
            return float(text[:-1]) / 100.0
        return float(text)
    return float(value)


def parse_category_text(text: Any) -> Dict[str, float]:
    """Parse a category composition string such as ``"main:0.5,side:0.3,drink:0.2"``.

    Accepted separators between entries are ',', ';' and '|'. A JSON object is also accepted.
    """
    if text is None:
        return {}
    raw = str(text).strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid category JSON: {raw!r}") from exc
        return {str(k).strip(): to_float(v) for k, v in data.items()}
    result: Dict[str, float] = {}
    for part in re.split(r"[,;|]", raw):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, value = part.rsplit(":", 1)
        elif "=" in part:
            name, value = part.rsplit("=", 1)
        else:
            raise ValueError(f"invalid category entry {part!r}; expected name:ratio")
        name = name.strip()
        if not name:
            raise ValueError(f"category name missing in {part!r}")
        result[name] = to_float(value)
    return result


@dataclass
class Project:
    """A chain-restaurant store project.

    Ratio fields are fractions (0.35 means 35%). ``categories`` maps category name
    to its share of the product mix.
    """

    name: str = "unnamed_store"
    city: str = ""
    area: str = ""
    business_circle_type: str = "commercial"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 0.0
    daily_customers: float = 0.0
    conversion_rate: float = 0.0
    ingredient_cost_ratio: float = 0.0
    packaging_cost_ratio: float = 0.0
    monthly_rent: float = 0.0
    monthly_labor_cost: float = 0.0
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def __post_init__(self) -> None:
        self.name = str(self.name).strip() or "unnamed_store"
        self.city = str(self.city or "").strip()
        self.area = str(self.area or "").strip()
        self.business_circle_type = str(self.business_circle_type or "").strip() or "commercial"
        for attr in FLOAT_FIELDS:
            setattr(self, attr, to_float(getattr(self, attr)))
        self.categories = {
            str(k).strip(): to_float(v) for k, v in dict(self.categories or {}).items()
        }

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary of the project."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary, ignoring unknown keys."""
        names = {f.name for f in fields(cls)}
        kwargs = {key: value for key, value in data.items() if key in names}
        return cls(**kwargs)
