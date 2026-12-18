"""Domain models for satellite store feasibility projects."""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
PROJECT_FORMAT = "JSON"


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@dataclass
class TieredCostRule:
    """A volume-based cost rule, e.g. ingredient discounts for bulk purchasing.

    threshold:        monthly order count that activates the rule
    discount_rate:    discount applied to the ingredient cost ratio (0.03 = 3%)
    rule_description: human-readable description of the rule
    """

    threshold: float
    discount_rate: float
    rule_description: str = ""


def default_tiered_rules() -> List[TieredCostRule]:
    """Industry-style default tiered cost structure."""
    return [
        TieredCostRule(3000.0, 0.03, "Bulk ingredient purchasing: at least 3000 orders/month"),
        TieredCostRule(6000.0, 0.06, "Bulk ingredient purchasing: at least 6000 orders/month"),
    ]


@dataclass
class Project:
    """A store feasibility project.

    categories: dict mapping category name (optionally "level1/level2/level3") to its proportion.
    Percentages (sum to 100) are accepted and normalised during analysis.
    """

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = "mixed"
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 30.0
    daily_customers: float = 300.0
    conversion_rate: float = 0.5
    ingredient_cost_ratio: float = 0.35
    packaging_cost_ratio: float = 0.04
    monthly_rent: float = 30000.0
    monthly_labor_cost: float = 40000.0
    monthly_marketing_cost: float = 5000.0
    commission_rate: float = 0.05
    platform_fee_rate: float = 0.02
    initial_investment: float = 500000.0
    platform_subsidy_rate: float = DEFAULT_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    tiered_cost_rules: List[TieredCostRule] = field(default_factory=default_tiered_rules)
    file_path: str = ""
    format: str = PROJECT_FORMAT
    created_at: str = field(default_factory=_now_iso)
    last_modified_at: str = field(default_factory=_now_iso)

    def touch(self) -> None:
        """Update the last-modified timestamp."""
        self.last_modified_at = _now_iso()

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the project to a JSON-compatible dictionary."""
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Create a project from a dictionary, ignoring unknown keys."""
        known = {f.name for f in dataclasses.fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        rules = kwargs.get("tiered_cost_rules")
        if rules is not None:
            kwargs["tiered_cost_rules"] = [
                r if isinstance(r, TieredCostRule) else TieredCostRule(**r) for r in rules
            ]
        if kwargs.get("categories") is None:
            kwargs["categories"] = {}
        return cls(**kwargs)


def parse_categories(text: str) -> Dict[str, float]:
    """Parse 'name:ratio;name:ratio' (also '|' or '=' separators) into a dict.

    Ratios ending with '%' are converted to fractions.
    """
    result: Dict[str, float] = {}
    for part in re.split(r"[;|]", text or ""):
        if ":" in part:
            key, value = part.rsplit(":", 1)
        elif "=" in part:
            key, value = part.rsplit("=", 1)
        else:
            continue
        key = key.strip()
        value = value.strip()
        try:
            if value.endswith("%"):
                number = float(value[:-1]) / 100.0
            else:
                number = float(value)
        except ValueError:
            continue
        if key:
            result[key] = number
    return result
