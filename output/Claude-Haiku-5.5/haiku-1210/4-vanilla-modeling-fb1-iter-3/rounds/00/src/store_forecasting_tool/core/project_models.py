"""Project data model and JSON persistence for store projects."""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Union

PACKAGE_DIR = Path(__file__).resolve().parents[1]  # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                        # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEPRECIATION_MONTHS = 36

INIT_FIELDS = (
    "name", "city", "area", "business_circle_type", "longitude", "latitude",
    "categories", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
    "platform_fee_rate", "initial_investment",
)
NUMERIC_FIELDS = (
    "longitude", "latitude", "avg_item_price", "daily_customers", "conversion_rate",
    "ingredient_cost_ratio", "packaging_cost_ratio", "monthly_rent",
    "monthly_labor_cost", "monthly_marketing_cost", "commission_rate",
    "platform_fee_rate", "initial_investment",
)
TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


class Project:
    """A chain-store project: geography, category mix and cost parameters."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
    ) -> None:
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)  # region
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories: Dict[str, float] = {str(k): float(v) for k, v in dict(categories).items()}
        self.avg_item_price = float(avg_item_price)
        self.daily_customers = float(daily_customers)
        self.conversion_rate = float(conversion_rate)
        self.ingredient_cost_ratio = float(ingredient_cost_ratio)
        self.packaging_cost_ratio = float(packaging_cost_ratio)
        self.monthly_rent = float(monthly_rent)
        self.monthly_labor_cost = float(monthly_labor_cost)
        self.monthly_marketing_cost = float(monthly_marketing_cost)
        self.commission_rate = float(commission_rate)
        self.platform_fee_rate = float(platform_fee_rate)
        self.initial_investment = float(initial_investment)

        # Forecast parameters (adjustable from the CLI)
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence: Dict[str, float] = {
            k: DEFAULT_CATEGORY_INFLUENCE for k in self.categories
        }

        now = datetime.now()
        self.id: str = uuid.uuid4().hex
        self.created_at: datetime = now
        self.updated_at: datetime = now
        self.file_path: Optional[str] = None

    def to_dict(self) -> Dict[str, object]:
        data: Dict[str, object] = {"id": self.id}
        for field in INIT_FIELDS:
            value = getattr(self, field)
            data[field] = dict(value) if isinstance(value, dict) else value
        data["subsidy_rate"] = self.subsidy_rate
        data["price_elasticity"] = self.price_elasticity
        data["category_influence"] = dict(self.category_influence)
        data["created_at"] = self.created_at.isoformat()
        data["updated_at"] = self.updated_at.isoformat()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, object]) -> "Project":
        project = cls(**{field: data[field] for field in INIT_FIELDS})
        if "id" in data:
            project.id = str(data["id"])
        project.subsidy_rate = float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE))
        project.price_elasticity = float(data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY))
        influence = data.get("category_influence") or {}
        project.category_influence = {
            k: float(influence.get(k, DEFAULT_CATEGORY_INFLUENCE)) for k in project.categories
        }
        if data.get("created_at"):
            project.created_at = datetime.fromisoformat(str(data["created_at"]))
        if data.get("updated_at"):
            project.updated_at = datetime.fromisoformat(str(data["updated_at"]))
        return project

    def save(self, path: Union[str, Path, None] = None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        target = Path(path) if path else PROJECTS_DIR / f"{safe_filename(self.name)}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        self.updated_at = datetime.now()
        target.write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        target = Path(path)
        data = json.loads(target.read_text(encoding="utf-8"))
        project = cls.from_dict(data)
        project.file_path = str(target)
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r})"


def safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return cleaned or "project"


def list_project_files(directory: Union[str, Path, None] = None) -> List[Path]:
    folder = Path(directory) if directory else PROJECTS_DIR
    if not folder.exists():
        return []
    return sorted(folder.glob("*.json"))


def parse_category_string(text: str) -> Dict[str, float]:
    """Parse 'Staple:0.5,Drink:0.3' (also accepts ';', '|', '=') into a dict."""
    result: Dict[str, float] = {}
    for part in re.split(r"[,;|]", text or ""):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part)
        if len(pieces) != 2 or not pieces[0].strip():
            raise ValueError(f"Invalid category entry '{part}'. Use name:ratio.")
        try:
            ratio = float(pieces[1].strip().rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"Invalid ratio in '{part}'.") from exc
        if ratio > 1.0 and ratio <= 100.0:
            ratio /= 100.0
        result[pieces[0].strip()] = ratio
    return result
