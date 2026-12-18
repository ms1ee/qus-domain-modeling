"""Core data model, validation rules and JSON project storage."""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Dict, List, Union

# <task root>/src/data/projects/
PROJECTS_DIR = Path(__file__).resolve().parents[2] / "data" / "projects"

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "transport_hub",
    "office",
    "tourist",
    "campus",
    "mixed",
    "residential",
)

# Parameters in the fixed order in which they are entered (and reported).
PARAMETER_ORDER = (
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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

# Hard range limits (inclusive) for numeric fields.
RANGE_LIMITS: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 100_000_000.0),
    "monthly_labor_cost": (0.0, 100_000_000.0),
    "monthly_marketing_cost": (0.0, 100_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
    "platform_subsidy_rate": (0.0, 1.0),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.0, 10.0),
}

# Industry-standard benchmark ranges: (low, high, description).
BENCHMARKS: Dict[str, tuple] = {
    "ingredient_cost_ratio": (0.28, 0.35, "food ingredient cost typically 28%-35% of revenue"),
    "packaging_cost_ratio": (0.02, 0.05, "packaging typically 2%-5% of revenue"),
    "platform_fee_rate": (0.10, 0.25, "delivery platform fees typically 10%-25%"),
    "commission_rate": (0.00, 0.06, "commission typically 0%-6%"),
    "conversion_rate": (0.15, 0.45, "in-store conversion typically 15%-45%"),
    "platform_subsidy_rate": (0.00, 0.10, "platform subsidies typically 0%-10%"),
}


@dataclass
class Project:
    """A store project. ``categories`` maps category name -> share ratio."""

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
    platform_subsidy_rate: float = 0.05
    price_elasticity: float = 1.5
    category_influence_factor: float = 1.0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        known = {f.name for f in fields(cls)}
        kwargs = {k: v for k, v in data.items() if k in known}
        if "categories" in kwargs and kwargs["categories"] is not None:
            kwargs["categories"] = {str(k): float(v) for k, v in kwargs["categories"].items()}
        return cls(**kwargs)


def validate_project(project: Project) -> List[str]:
    """Validate a project.

    Returns a list of logical-consistency and benchmark warnings.
    Raises ValueError listing every hard range violation.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_LIMITS.items():
        raw = getattr(project, field_name)
        try:
            value = float(raw)
        except (TypeError, ValueError):
            errors.append(f"'{field_name}' must be numeric, got {raw!r}.")
            continue
        if not math.isfinite(value):
            errors.append(f"'{field_name}' must be finite.")
            continue
        if value < low or value > high:
            errors.append(f"'{field_name}' = {value} is outside the allowed range [{low}, {high}].")

    cats = project.categories or {}
    if not cats:
        warnings.append("No category composition provided.")
    else:
        if any(float(v) < 0 for v in cats.values()):
            errors.append("Category ratios must not be negative.")
        total = sum(float(v) for v in cats.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category ratios sum to {total:.3f}; they should sum to 1.0.")

    if project.business_circle_type not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not one of "
            f"{', '.join(BUSINESS_CIRCLE_TYPES)}; a neutral exposure factor will be used."
        )

    # Logical consistency prompts.
    if project.ingredient_cost_ratio + project.packaging_cost_ratio >= 0.6:
        warnings.append("Ingredient plus packaging costs exceed 60% of revenue; margins will be very thin.")
    if project.commission_rate + project.platform_fee_rate > 0.35:
        warnings.append("Commission plus platform fees exceed 35% of revenue; check the channel terms.")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("Daily customers are positive but conversion rate is 0; no orders will be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0 months.")
    if project.monthly_rent + project.monthly_labor_cost > 0 and project.avg_item_price > 0:
        pass

    # Industry benchmarks.
    for field_name, (low, high, desc) in BENCHMARKS.items():
        try:
            value = float(getattr(project, field_name))
        except (TypeError, ValueError):
            continue
        if value < low or value > high:
            warnings.append(
                f"Benchmark check: {field_name} = {value:.3f} is outside {low:.2f}-{high:.2f} ({desc})."
            )

    if errors:
        raise ValueError("; ".join(errors))
    return warnings


def _safe_filename(name: str) -> str:
    return re.sub(r"[^\w\-]+", "_", str(name).strip()) or "project"


def save_project(project: Project, directory: Union[str, Path, None] = None) -> Path:
    """Save a project as JSON; returns the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    path.write_text(json.dumps(project.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_project(path_or_name: Union[str, Path]) -> Project:
    """Load a project from a JSON file path or from a project name under PROJECTS_DIR."""
    candidate = Path(path_or_name)
    if not candidate.exists():
        candidate = PROJECTS_DIR / f"{_safe_filename(str(path_or_name))}.json"
    if not candidate.exists():
        raise FileNotFoundError(f"Project file not found: {path_or_name}")
    data = json.loads(candidate.read_text(encoding="utf-8"))
    return Project.from_dict(data)


def list_projects() -> List[str]:
    """Return the names of saved projects in PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(p.stem for p in PROJECTS_DIR.glob("*.json"))
