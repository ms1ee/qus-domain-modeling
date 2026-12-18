"""Project data model with JSON persistence."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ..config import PROJECTS_DIR

# Numeric parameters in the order they are entered by the user (CLI) and
# the order used when ranking sensitivity factors.
ENTRY_ORDER: List[str] = [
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
]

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

DEFAULT_PROJECT_VALUES: Dict[str, Any] = {
    "city": "Shenzhen",
    "area": "Nanshan",
    "business_circle_type": "commercial",
    "longitude": 113.93,
    "latitude": 22.53,
    "avg_item_price": 35.0,
    "daily_customers": 800.0,
    "conversion_rate": 0.30,
    "ingredient_cost_ratio": 0.32,
    "packaging_cost_ratio": 0.04,
    "monthly_rent": 30000.0,
    "monthly_labor_cost": 45000.0,
    "monthly_marketing_cost": 5000.0,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.03,
    "initial_investment": 800000.0,
    "subsidy_rate": 0.05,
    "price_elasticity": 1.5,
    "category_influence_factor": 1.0,
}

DEFAULT_CATEGORIES: Dict[str, float] = {"main": 0.6, "drink": 0.2, "snack": 0.2}


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"main:0.6,drink:0.2"`` style text into a category dict."""
    result: Dict[str, float] = {}
    for chunk in re.split(r"[,;]", text):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" not in chunk:
            raise ValueError(f"Invalid category entry '{chunk}', expected name:ratio")
        name, ratio = chunk.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError("Category name must not be empty")
        result[name] = float(ratio.strip())
    if not result:
        raise ValueError("At least one category is required")
    return result


@dataclass
class Project:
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
    subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0
    created_at: datetime = field(default_factory=datetime.now)
    last_modified_at: datetime = field(default_factory=datetime.now)
    file_path: str = ""

    # ------------------------------------------------------------------ #
    # Serialization
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {}
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, datetime):
                value = value.isoformat(timespec="seconds")
            elif isinstance(value, dict):
                value = dict(value)
            data[f.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        names = {f.name for f in fields(cls)}
        kwargs: Dict[str, Any] = {k: v for k, v in data.items() if k in names}
        for key in ("created_at", "last_modified_at"):
            if isinstance(kwargs.get(key), str):
                kwargs[key] = datetime.fromisoformat(kwargs[key])
        for key in NUMERIC_FIELDS:
            if key in kwargs and kwargs[key] is not None:
                kwargs[key] = float(kwargs[key])
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs.get("categories", {})).items()
        }
        return cls(**kwargs)

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    @staticmethod
    def project_file_for(name: str) -> Path:
        safe = re.sub(r"[^\w\-]+", "_", name.strip()) or "project"
        return PROJECTS_DIR / f"{safe}.json"

    def save(self, path: Optional[Union[str, Path]] = None) -> Path:
        target = Path(path) if path else self.project_file_for(self.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_modified_at = datetime.now()
        self.file_path = str(target)
        with open(target, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, ensure_ascii=False, indent=2)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        target = Path(path)
        with open(target, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        project = cls.from_dict(data)
        project.file_path = str(target)
        return project

    @staticmethod
    def list_saved_projects() -> List[Path]:
        if not PROJECTS_DIR.exists():
            return []
        return sorted(PROJECTS_DIR.glob("*.json"))
