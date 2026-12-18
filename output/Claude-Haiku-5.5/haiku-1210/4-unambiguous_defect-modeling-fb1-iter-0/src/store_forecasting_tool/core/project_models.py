"""Project data model and JSON persistence."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field, fields
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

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

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")

_UNSAFE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_filename(name: str) -> str:
    """Convert a project name into a file-system safe base name."""
    cleaned = _UNSAFE_CHARS.sub("_", (name or "").strip())
    return cleaned or "project"


@dataclass
class Project:
    """A store project: geography, category mix and key cost parameters.

    Notes on units:
      * ``daily_customers`` is the daily passing (potential) customer flow around the store.
      * ``conversion_rate`` is the base order conversion rate of in-store visitors (0-1).
      * ``*_ratio`` / ``*_rate`` fields are fractions (0.35 means 35%).
      * ``monthly_*`` and ``initial_investment`` are amounts in the store currency.
      * ``categories`` maps category name to its proportion of sales (fractions summing to 1).
      * ``area`` is the region name (text).
    """

    name: str
    city: str = ""
    area: str = ""
    business_circle_type: str = ""
    longitude: float = 0.0
    latitude: float = 0.0
    categories: Dict[str, float] = field(default_factory=dict)
    avg_item_price: float = 0.0
    daily_customers: float = 0.0
    conversion_rate: float = 0.0
    ingredient_cost_ratio: float = 0.0
    packaging_cost_ratio: float = 0.0
    monthly_rent: float = 0.0
    monthly_labor_cost: float = 0.0
    monthly_marketing_cost: float = 0.0
    commission_rate: float = 0.0
    platform_fee_rate: float = 0.0
    initial_investment: float = 0.0
    project_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: str = field(default_factory=_now_iso)
    last_modified_at: str = field(default_factory=_now_iso)
    file_path: str = ""

    def category_proportion_sum(self) -> float:
        """Return the sum of all category proportions."""
        return float(sum(float(v) for v in self.categories.values()))

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the project to a JSON-compatible dictionary."""
        data: Dict[str, Any] = {}
        for f in fields(self):
            if f.name == "file_path":
                continue
            value = getattr(self, f.name)
            if f.name == "categories":
                value = {str(k): float(v) for k, v in dict(value).items()}
            elif f.name in NUMERIC_FIELDS:
                value = float(value)
            data[f.name] = value
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        """Build a project from a dictionary (e.g. parsed JSON)."""
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known and k != "file_path"}
        if not str(kwargs.get("name", "") or "").strip():
            raise ValueError("project name is required")
        kwargs["name"] = str(kwargs["name"]).strip()
        for key in TEXT_FIELDS:
            if key in kwargs:
                kwargs[key] = "" if kwargs[key] is None else str(kwargs[key])
        for key in NUMERIC_FIELDS:
            if key in kwargs:
                kwargs[key] = float(kwargs[key] or 0.0)
        kwargs["categories"] = {
            str(k): float(v) for k, v in dict(kwargs.get("categories") or {}).items()
        }
        return cls(**kwargs)

    def save(self, path: Optional[Union[str, Path]] = None) -> Path:
        """Save the project as JSON. Default location: src/data/projects/<name>.json."""
        if path is None:
            target = PROJECTS_DIR / f"{safe_filename(self.name)}.json"
        else:
            target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_modified_at = _now_iso()
        payload = self.to_dict()
        with target.open("w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path: Union[str, Path]) -> "Project":
        """Load a project from a JSON file."""
        source = Path(path)
        with source.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        project = cls.from_dict(data)
        project.file_path = str(source)
        return project

    def validate(self) -> List[str]:
        """Run range checks, logical consistency checks and benchmark comparisons."""
        from .validation import validate_project

        return validate_project(self)


def list_saved_projects() -> List[Path]:
    """Return the JSON project files stored under src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
