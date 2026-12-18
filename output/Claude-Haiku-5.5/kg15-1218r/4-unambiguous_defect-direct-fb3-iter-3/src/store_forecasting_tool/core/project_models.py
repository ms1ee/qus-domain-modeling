"""Project data model, JSON persistence and shared path constants."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Dict, List, Optional, Union

# src/store_forecasting_tool/core/project_models.py -> parents[2] is src/
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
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
)


@dataclass
class Project:
    """A single store project.

    Ratios and rates are fractions (e.g. 0.32 means 32%).
    ``categories`` maps category name to its share of sales (ratios).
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

    def to_dict(self) -> dict:
        data = asdict(self)
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        missing = [f.name for f in fields(cls) if f.name not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        values: dict = {}
        for key in TEXT_FIELDS:
            values[key] = str(data[key])
        for key in FLOAT_FIELDS:
            values[key] = float(data[key])
        categories = data["categories"]
        if not isinstance(categories, dict):
            raise ValueError("'categories' must be a JSON object")
        values["categories"] = {str(k): float(v) for k, v in categories.items()}
        return cls(**values)


def project_file_path(name: str, directory: Optional[Union[str, Path]] = None) -> Path:
    """Return the JSON file path for a project name."""
    base = Path(directory) if directory else PROJECTS_DIR
    safe_name = re.sub(r"[^\w\-]+", "_", str(name).strip()) or "project"
    return base / f"{safe_name}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON and return the written path."""
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path_or_name: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project from a JSON file path or from a project name in the store."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = project_file_path(str(path_or_name), directory)
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[Path]:
    """List JSON project files in the project store."""
    base = Path(directory) if directory else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(base.glob("*.json"))
