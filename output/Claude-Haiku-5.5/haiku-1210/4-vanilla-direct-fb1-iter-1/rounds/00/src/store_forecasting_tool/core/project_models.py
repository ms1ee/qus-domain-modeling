"""Project data model: range validation, consistency checks, industry benchmarks
and JSON persistence for store projects."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

PACKAGE_DIR = Path(__file__).resolve().parents[1]      # src/store_forecasting_tool
SRC_DIR = PACKAGE_DIR.parent                            # src
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0

# Industry-standard benchmark ranges (low, high) for critical metrics.
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "avg_item_price": (20.0, 60.0),
    "conversion_rate": (0.10, 0.40),
    "ingredient_cost_ratio": (0.28, 0.36),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.03, 0.10),
    "platform_fee_rate": (0.00, 0.08),
}

# Allowed numeric ranges (inclusive) for every numeric input.
_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 0.99),
    "packaging_cost_ratio": (0.0, 0.99),
    "monthly_rent": (0.0, 1e9),
    "monthly_labor_cost": (0.0, 1e9),
    "monthly_marketing_cost": (0.0, 1e9),
    "commission_rate": (0.0, 0.99),
    "platform_fee_rate": (0.0, 0.99),
    "initial_investment": (0.0, 1e10),
    "platform_subsidy_rate": (0.0, 0.99),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.0, 5.0),
}


@dataclass
class Project:
    """A chain-store project with location, category, and cost parameters.

    ``categories`` maps a category name to its share of sales (ratios summing to 1).
    ``platform_subsidy_rate``, ``price_elasticity`` and ``category_influence_factor``
    are the adjustable operational variables used by the forecasting engine.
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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        for text_field in ("city", "area", "business_circle_type"):
            setattr(self, text_field, str(getattr(self, text_field)).strip())
        for numeric_field in _RANGES:
            value = getattr(self, numeric_field)
            try:
                setattr(self, numeric_field, float(value))
            except (TypeError, ValueError):
                pass  # validate() reports the problem
        self.categories = {str(k).strip(): v for k, v in dict(self.categories or {}).items()}
        for key in list(self.categories):
            try:
                self.categories[key] = float(self.categories[key])
            except (TypeError, ValueError):
                pass
        self.validate()

    # ------------------------------------------------------------------ validation
    def validate(self) -> None:
        """Raise ValueError listing every range or logical error found."""
        errors: List[str] = []

        if not self.name:
            errors.append("name must not be empty")
        elif re.search(r'[\\/:*?"<>|]', self.name):
            errors.append("name contains characters that are not allowed in file names")

        for label in ("city", "area", "business_circle_type"):
            if not str(getattr(self, label) or "").strip():
                errors.append(f"{label} must not be empty")

        for field_name, (low, high) in _RANGES.items():
            value = getattr(self, field_name)
            try:
                number = float(value)
            except (TypeError, ValueError):
                errors.append(f"{field_name} must be a number, got {value!r}")
                continue
            if not math.isfinite(number) or not (low <= number <= high):
                errors.append(
                    f"{field_name}={value} is outside the allowed range [{low:g}, {high:g}]"
                )

        if not self.categories:
            errors.append("categories must contain at least one category")
        else:
            total = 0.0
            for category, ratio in self.categories.items():
                if not category:
                    errors.append("category names must not be empty")
                try:
                    r = float(ratio)
                except (TypeError, ValueError):
                    errors.append(f"category '{category}' ratio must be a number")
                    continue
                if not (0.0 <= r <= 1.0):
                    errors.append(f"category '{category}' ratio must be between 0 and 1")
                total += r
            if abs(total - 1.0) > 0.01:
                errors.append(f"category ratios must sum to 1 (current sum {total:.3f})")

        if errors:
            raise ValueError("; ".join(errors))

    def consistency_warnings(self) -> List[str]:
        """Return non-fatal logical-consistency and benchmark warnings."""
        notes: List[str] = []
        for key, (low, high) in BENCHMARKS.items():
            value = float(getattr(self, key))
            if value < low or value > high:
                notes.append(
                    f"{key}={value:g} is outside the industry benchmark range [{low:g}, {high:g}]"
                )

        variable_total = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_total >= 0.8:
            notes.append(
                f"Variable cost ratios total {variable_total:.1%} of price; "
                "contribution margin is very thin"
            )
        if self.daily_customers == 0:
            notes.append("daily_customers is 0; no order volume can be forecast")
        if self.conversion_rate == 0:
            notes.append("conversion_rate is 0; no in-store orders will be forecast")
        if self.categories and len(self.categories) > 1:
            top = max(self.categories.values())
            if top >= 0.9:
                notes.append(
                    f"One category accounts for {top:.0%} of sales; consider diversifying the menu"
                )
        if self.platform_subsidy_rate > 0.2:
            notes.append(
                f"Platform subsidy rate {self.platform_subsidy_rate:.0%} is unusually high"
            )
        fixed_total = self.monthly_rent + self.monthly_labor_cost + self.monthly_marketing_cost
        if fixed_total > 0 and self.initial_investment == 0:
            notes.append("Monthly fixed costs are set but initial investment is zero")
        return notes

    # ------------------------------------------------------------------ serialisation
    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        return cls(**kwargs)


# ---------------------------------------------------------------------- persistence
def project_file_path(name: str) -> Path:
    return PROJECTS_DIR / f"{name}.json"


def save_project(project: Project, directory: Optional[Union[str, Path]] = None) -> Path:
    """Save a project as JSON; returns the written file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{project.name}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: Union[str, Path]) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(str(name_or_path))
    if not path.exists():
        raise FileNotFoundError(f"Project file not found: {path}")
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Names of all saved projects."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
