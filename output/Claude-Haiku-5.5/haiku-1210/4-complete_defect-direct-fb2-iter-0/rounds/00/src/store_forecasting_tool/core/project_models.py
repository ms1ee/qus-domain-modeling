"""Project data model and shared file-system locations."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, Mapping

PACKAGE_DIR = Path(__file__).resolve().parents[1]      # src/store_forecasting_tool
SRC_DIR = Path(__file__).resolve().parents[2]          # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


@dataclass
class Project:
    """A chain-store project: location, category mix, prices and cost parameters.

    categories: dict mapping category name -> proportion (ratio in [0, 1]).
    Ratio fields are fractions (e.g. 0.32 == 32%). Money fields are in CNY.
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
        """Serialise the project into a JSON-compatible dictionary."""
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: Dict[str, Any] = {}
        for n in names:
            if n == "categories":
                kwargs[n] = {str(k): float(v) for k, v in dict(data[n]).items()}
            elif n in _TEXT_FIELDS:
                kwargs[n] = str(data[n])
            else:
                kwargs[n] = float(data[n])
        return cls(**kwargs)
