"""Project data model shared by all modules."""

from __future__ import annotations

from dataclasses import MISSING, asdict, dataclass, fields
from typing import Any, Dict, Mapping

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

STRING_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A single store project.

    Ratio fields (ingredient/packaging/commission/platform fee, conversion_rate,
    subsidy_rate) are fractions between 0 and 1. ``categories`` maps the
    category name to its share of the menu (ratios summing to 1).

    The last three fields are optional operational variables adjustable by the
    user: platform subsidy rate, price elasticity coefficient and category
    influence factor.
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
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a mapping, applying defaults for optional fields.

        Raises ValueError when a required field is missing or malformed.
        """
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            raw = data.get(f.name)
            missing = raw is None or (isinstance(raw, str) and raw.strip() == "")
            if missing:
                if f.default is not MISSING:
                    continue
                raise ValueError(f"missing required field: {f.name}")
            kwargs[f.name] = _coerce(f.name, raw)
        return cls(**kwargs)


def _coerce(name: str, value: Any) -> Any:
    if name == "categories":
        if isinstance(value, str):
            raise ValueError("categories must be a mapping of name to ratio")
        return {str(k).strip(): float(v) for k, v in dict(value).items()}
    if name in STRING_FIELDS:
        return str(value).strip()
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"field {name} must be numeric, got {value!r}") from exc
