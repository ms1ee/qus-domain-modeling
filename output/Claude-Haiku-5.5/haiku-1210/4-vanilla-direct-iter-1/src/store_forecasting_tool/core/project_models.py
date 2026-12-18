"""Project data model with JSON persistence helpers.

Project files are stored as JSON under ``src/data/projects/``.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Dict, List, Optional, Union

SRC_ROOT = Path(__file__).resolve().parents[2]
PROJECTS_DIR = SRC_ROOT / "data" / "projects"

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
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)


@dataclass
class Project:
    """A chain-store project with geographic, operational and cost parameters.

    ``categories`` maps category name to its proportion of the menu (ratios).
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
        """Serialize the project into a JSON-compatible dictionary."""
        data = {f.name: getattr(self, f.name) for f in fields(self)}
        data["categories"] = {str(k): float(v) for k, v in self.categories.items()}
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Build a project from a dictionary produced by :meth:`to_dict`."""
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        kwargs: dict = {}
        for n in TEXT_FIELDS:
            kwargs[n] = str(data[n])
        for n in NUMERIC_FIELDS:
            kwargs[n] = float(data[n])
        kwargs["categories"] = {str(k): float(v) for k, v in dict(data["categories"]).items()}
        return cls(**kwargs)


def sanitize_filename(name: str) -> str:
    """Turn a project name into a safe file stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def _base_dir(directory: Optional[Union[str, Path]]) -> Path:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as ``<name>.json`` and return the written path."""
    base = _base_dir(directory)
    path = base / f"{sanitize_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as fh:
        json.dump(project.to_dict(), fh, indent=2, ensure_ascii=False)
    return path


def load_project(name_or_path: Union[str, Path], directory: Optional[Union[str, Path]] = None) -> Project:
    """Load a project either from an explicit JSON path or by project name."""
    path = Path(name_or_path)
    if not path.is_file():
        path = _base_dir(directory) / f"{sanitize_filename(str(name_or_path))}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Project file not found: {name_or_path}")
    with path.open("r", encoding="utf-8") as fh:
        return Project.from_dict(json.load(fh))


def list_projects(directory: Optional[Union[str, Path]] = None) -> List[str]:
    """Return the names (file stems) of all saved projects."""
    base = _base_dir(directory)
    return sorted(p.stem for p in base.glob("*.json"))


def scale_percentages(values: Dict[str, float]) -> Dict[str, float]:
    """If any value looks like a percentage (>1), divide all values by 100."""
    if values and any(v > 1.0 for v in values.values()):
        return {k: v / 100.0 for k, v in values.items()}
    return dict(values)


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"main:0.6,side:0.25,drink:0.15"`` into a category dictionary."""
    result: Dict[str, float] = {}
    for part in str(text).split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid category entry '{part}', expected name:ratio")
        label, value = part.split(":", 1)
        value = value.strip().replace("%", "")
        try:
            result[label.strip()] = float(value)
        except ValueError as exc:
            raise ValueError(f"Invalid ratio for category '{label.strip()}'") from exc
    return scale_percentages(result)
