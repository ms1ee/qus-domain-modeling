"""Project data model (store-level inputs) and JSON persistence."""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Union

from .paths import PROJECTS_DIR

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
PROJECT_FILE_SUFFIX = ".json"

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
# Fixed entry order of parameters (constructor order). Used for CLI prompts,
# CSV export/import and the ordering of key profitability factors in reports.
ENTRY_ORDER = (
    "name",
    "city",
    "area",
    "business_circle_type",
    "longitude",
    "latitude",
    "categories",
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
# Extra adjustable parameters that are not constructor arguments.
EXTRA_FIELDS = ("subsidy_rate", "price_elasticity", "category_influence_factor")


class Project:
    """A chain-store project: location, category mix, and cost parameters."""

    def __init__(
        self,
        name,
        city,
        area,
        business_circle_type,
        longitude,
        latitude,
        categories,
        avg_item_price,
        daily_customers,
        conversion_rate,
        ingredient_cost_ratio,
        packaging_cost_ratio,
        monthly_rent,
        monthly_labor_cost,
        monthly_marketing_cost,
        commission_rate,
        platform_fee_rate,
        initial_investment,
    ):
        self.name = str(name).strip()
        self.city = str(city).strip()
        self.area = str(area).strip()
        self.business_circle_type = str(business_circle_type).strip()
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k).strip(): float(v) for k, v in dict(categories).items()}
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

        # Adjustable simulation parameters (not constructor arguments).
        self.subsidy_rate = DEFAULT_SUBSIDY_RATE
        self.price_elasticity = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        now = datetime.now().isoformat(timespec="seconds")
        self.project_id = uuid.uuid4().hex[:8]
        self.created_at = now
        self.updated_at = now
        self.file_path: Optional[str] = None

    def touch(self) -> None:
        """Refresh the update timestamp."""
        self.updated_at = datetime.now().isoformat(timespec="seconds")

    def copy_with(self, **overrides: Any) -> "Project":
        """Return a deep copy with some attributes replaced (used for sensitivity)."""
        clone = copy.deepcopy(self)
        for key, value in overrides.items():
            if not hasattr(clone, key):
                raise AttributeError(f"Project has no attribute '{key}'")
            setattr(clone, key, value)
        return clone

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {field: getattr(self, field) for field in ENTRY_ORDER}
        for field in EXTRA_FIELDS:
            data[field] = getattr(self, field)
        data["project_id"] = self.project_id
        data["created_at"] = self.created_at
        data["updated_at"] = self.updated_at
        return data

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "Project":
        missing = [field for field in ENTRY_ORDER if field not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        kwargs = {field: data[field] for field in ENTRY_ORDER}
        project = cls(**kwargs)
        for field in EXTRA_FIELDS:
            if field in data:
                setattr(project, field, float(data[field]))
        if "project_id" in data:
            project.project_id = str(data["project_id"])
        if "created_at" in data:
            project.created_at = str(data["created_at"])
        if "updated_at" in data:
            project.updated_at = str(data["updated_at"])
        return project


def _safe_stem(name: str) -> str:
    stem = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    return stem or "project"


def resolve_project_path(name_or_path: Union[str, Path]) -> Path:
    """Resolve a project name or file path to a JSON file path."""
    text = str(name_or_path).strip()
    candidate = Path(text)
    if candidate.exists():
        return candidate.resolve()
    file_name = text if text.lower().endswith(PROJECT_FILE_SUFFIX) else text + PROJECT_FILE_SUFFIX
    return PROJECTS_DIR / file_name


def save_project(project: Project, path: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON. Defaults to src/data/projects/<name>.json."""
    if path is None:
        target = PROJECTS_DIR / f"{_safe_stem(project.name)}{PROJECT_FILE_SUFFIX}"
    else:
        target = Path(path)
        if not target.is_absolute() and len(target.parts) == 1:
            target = PROJECTS_DIR / target
        if target.suffix.lower() != PROJECT_FILE_SUFFIX:
            target = target.parent / (target.name + PROJECT_FILE_SUFFIX)
    target.parent.mkdir(parents=True, exist_ok=True)
    project.touch()
    with target.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    project.file_path = str(target)
    return target


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project from a JSON file (by name in src/data/projects or by path)."""
    target = resolve_project_path(name_or_path)
    if not target.exists():
        raise FileNotFoundError(f"project file not found: {target}")
    with target.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    project = Project.from_dict(data)
    project.file_path = str(target)
    return project


def list_saved_projects() -> List[str]:
    """Names (file stems) of all projects saved under src/data/projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob(f"*{PROJECT_FILE_SUFFIX}"))
