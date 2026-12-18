"""Core business data model for a satellite store project."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from typing import Any

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0


def now_iso() -> str:
    """Return the current local time as an ISO-8601 string (seconds precision)."""
    return datetime.now().isoformat(timespec="seconds")


def safe_filename(name: str) -> str:
    """Make a project name safe to use as a file name (only path-unsafe characters are replaced)."""
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", str(name).strip())
    return cleaned or "unnamed"


def parse_number(text: Any) -> float:
    """Parse a numeric text value. Supports thousands separators and percentage suffixes ('5%' -> 0.05)."""
    if isinstance(text, (int, float)):
        return float(text)
    raw = str(text).strip().replace(",", "")
    if not raw:
        raise ValueError("empty numeric value")
    if raw.endswith("%"):
        return float(raw[:-1].strip()) / 100.0
    return float(raw)


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'Name:0.4,Other:0.6' (also ';' or '|' separated, '=' or '%' allowed) into a dict."""
    result: dict[str, float] = {}
    if not text or not str(text).strip():
        return result
    for item in re.split(r"[,;|]", str(text)):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            name, ratio = item.rsplit(":", 1)
        elif "=" in item:
            name, ratio = item.rsplit("=", 1)
        else:
            raise ValueError(f"invalid category item '{item}', use name:ratio")
        name = name.strip()
        if not name:
            raise ValueError(f"category name missing in '{item}'")
        result[name] = parse_number(ratio)
    return result


@dataclass
class Project:
    """A satellite store planning project.

    categories maps category name -> proportion (0-1). Proportions should sum to 1.
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: str = field(default_factory=now_iso)
    last_saved_at: str = ""
    file_path: str = ""

    def copy_with(self, **changes: Any) -> "Project":
        """Return a copy of the project with some fields replaced."""
        return replace(self, **changes)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        """Build a project from a dict produced by to_dict()."""
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        kwargs["categories"] = {str(k): float(v) for k, v in dict(kwargs.get("categories", {})).items()}
        return cls(**kwargs)
