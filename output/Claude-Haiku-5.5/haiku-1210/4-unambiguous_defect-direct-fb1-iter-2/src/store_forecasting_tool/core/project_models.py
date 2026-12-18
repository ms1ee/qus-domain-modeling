"""Core data model for a store project and the project directory layout."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields, replace
from pathlib import Path
from typing import Any, Dict

# Directory layout: <task root>/src/store_forecasting_tool/core/project_models.py
PACKAGE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parents[2]
TASK_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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


@dataclass
class Project:
    """A single store project.

    Rates and ratios are stored as fractions (0.35 means 35%).
    categories maps a category name to its share of the menu (fractions).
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
        data = asdict(self)
        data["categories"] = dict(self.categories)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [f.name for f in fields(cls) if f.name not in data]
        if missing:
            raise ValueError("Missing project fields: " + ", ".join(missing))
        kwargs: Dict[str, Any] = {}
        for name in TEXT_FIELDS:
            kwargs[name] = str(data[name])
        for name in NUMERIC_FIELDS:
            kwargs[name] = float(data[name])
        categories = data["categories"] or {}
        if not isinstance(categories, dict):
            raise ValueError("categories must be a mapping of name -> ratio")
        kwargs["categories"] = {str(k): float(v) for k, v in categories.items()}
        return cls(**kwargs)

    def copy_with(self, **changes: Any) -> "Project":
        return replace(self, **changes)
