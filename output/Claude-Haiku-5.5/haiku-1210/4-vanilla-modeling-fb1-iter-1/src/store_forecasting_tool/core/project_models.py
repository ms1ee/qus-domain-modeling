"""Project data model with JSON persistence."""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional

from ..config import (
    DEFAULT_CATEGORY_INFLUENCE,
    DEFAULT_PRICE_ELASTICITY,
    DEFAULT_SUBSIDY_RATE,
    PROJECTS_DIR,
)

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
    "subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)


def safe_filename(name: str) -> str:
    """Turn a store name into a filesystem-safe base name."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name)).strip("_")
    return cleaned or "project"


@dataclass
class CostTier:
    """A tiered cost rule: when the daily order threshold is reached, the discount applies."""

    threshold: float
    discount_rate: float

    def __post_init__(self) -> None:
        self.threshold = float(self.threshold)
        self.discount_rate = float(self.discount_rate)

    def to_dict(self) -> dict[str, float]:
        return {"threshold": self.threshold, "discount_rate": self.discount_rate}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CostTier":
        return cls(threshold=data["threshold"], discount_rate=data["discount_rate"])


def _to_tiers(items: Optional[Iterable[Any]]) -> list[CostTier]:
    tiers: list[CostTier] = []
    for item in items or []:
        if isinstance(item, CostTier):
            tiers.append(item)
        elif isinstance(item, dict):
            tiers.append(CostTier.from_dict(item))
        else:
            threshold, rate = item
            tiers.append(CostTier(threshold, rate))
    return tiers


@dataclass
class Project:
    """A store business project: location, category mix, costs and scenario parameters."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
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
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE
    ingredient_cost_tiers: list = field(default_factory=list)
    platform_fee_tiers: list = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    file_path: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))

    def __post_init__(self) -> None:
        for name in NUMERIC_FIELDS:
            setattr(self, name, float(getattr(self, name)))
        self.name = str(self.name)
        self.categories = {str(k): float(v) for k, v in dict(self.categories or {}).items()}
        self.ingredient_cost_tiers = _to_tiers(self.ingredient_cost_tiers)
        self.platform_fee_tiers = _to_tiers(self.platform_fee_tiers)

    def to_dict(self) -> dict[str, Any]:
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        data["ingredient_cost_tiers"] = [t.to_dict() for t in self.ingredient_cost_tiers]
        data["platform_fee_tiers"] = [t.to_dict() for t in self.platform_fee_tiers]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        return cls(**kwargs)

    def save(self, path: Optional[str | Path] = None) -> Path:
        """Save the project as JSON. Default location: src/data/projects/<name>.json."""
        target = Path(path) if path else PROJECTS_DIR / f"{safe_filename(self.name)}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        target = Path(path)
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        project = cls.from_dict(data)
        project.file_path = str(target)
        return project


def list_project_files() -> list[Path]:
    """Return all saved project JSON files under src/data/projects/."""
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob("*.json"))
