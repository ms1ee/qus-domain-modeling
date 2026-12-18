"""Project data model with range validation, benchmarks and JSON persistence."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

_DATA_DIR = Path(__file__).resolve().parents[2] / "data"
PROJECTS_DIR = _DATA_DIR / "projects"
TEMPLATE_PATH = _DATA_DIR / "template.csv"

DAYS_PER_MONTH = 30

# Hard validation ranges: field -> (minimum, maximum)
NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 2000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e9),
    "monthly_labor_cost": (0.0, 1e9),
    "monthly_marketing_cost": (0.0, 1e9),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e10),
}

# Soft industry-standard benchmarks used for consistency prompts
BENCHMARKS: dict[str, tuple[float, float]] = {
    "avg_item_price": (20.0, 60.0),
    "conversion_rate": (0.20, 0.40),
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.03, 0.06),
    "commission_rate": (0.00, 0.05),
    "platform_fee_rate": (0.10, 0.20),
}

# Operating-cost ratios relative to monthly revenue
LABOR_RATIO_BENCHMARK: tuple[float, float] = (0.20, 0.30)
RENT_RATIO_BENCHMARK: tuple[float, float] = (0.08, 0.15)

_NUMERIC_FIELDS = tuple(NUMERIC_RANGES.keys())
_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _to_float(value: Any, field_name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be numeric, got {value!r}") from exc


def parse_ratio(text: str) -> float:
    """Parse a ratio such as ``0.35`` or ``35%`` into a float fraction."""
    raw = str(text).strip()
    if raw.endswith("%"):
        return float(raw[:-1].strip()) / 100.0
    return float(raw)


def parse_categories(text: str) -> dict[str, float]:
    """Parse ``'Hotpot:0.5;Fast food:0.3;Drinks:0.2'`` (``;`` or ``|`` separated)."""
    raw = str(text).strip()
    if not raw:
        return {}
    if raw.startswith("{"):
        data = json.loads(raw)
        return {str(k).strip(): _to_float(v, f"categories[{k}]") for k, v in data.items()}
    result: dict[str, float] = {}
    for part in re.split(r"[;|]", raw):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            name, ratio = part.split(":", 1)
        elif "=" in part:
            name, ratio = part.split("=", 1)
        else:
            raise ValueError(f"Invalid category entry {part!r}; use 'name:ratio'.")
        result[name.strip()] = parse_ratio(ratio)
    return result


@dataclass
class Project:
    """A chain-store site project. All fields are required keyword arguments.

    Ratios (conversion, cost ratios, commission, platform fee) are fractions in [0, 1].
    ``categories`` maps a category name to its share of the menu (shares sum to 1).
    """

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict[str, float]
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

    def __post_init__(self) -> None:
        for field_name in _TEXT_FIELDS:
            setattr(self, field_name, str(getattr(self, field_name)).strip())
        for field_name in _NUMERIC_FIELDS:
            setattr(self, field_name, _to_float(getattr(self, field_name), field_name))
        self.categories = {
            str(k).strip(): _to_float(v, f"categories[{k}]")
            for k, v in dict(self.categories).items()
        }

    def category_diversity(self) -> float:
        """Normalised Shannon entropy of the category mix in [0, 1]."""
        ratios = [r for r in self.categories.values() if r > 0]
        if len(ratios) <= 1:
            return 0.0
        total = sum(ratios)
        probs = [r / total for r in ratios]
        entropy = -sum(p * math.log(p) for p in probs)
        return entropy / math.log(len(probs))

    def estimated_monthly_revenue(self) -> float:
        return self.daily_customers * self.conversion_rate * self.avg_item_price * DAYS_PER_MONTH

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        names = [f.name for f in fields(cls)]
        missing = [n for n in names if n not in data]
        if missing:
            raise ValueError(f"Project data is missing fields: {', '.join(missing)}")
        return cls(**{n: data[n] for n in names})

    def validate(self) -> tuple[list[str], list[str]]:
        return validate_project(self)


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return ``(errors, warnings)``. Errors block analysis; warnings are advisory."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty.")
    for field_name in ("city", "area", "business_circle_type"):
        if not str(getattr(project, field_name)).strip():
            errors.append(f"{field_name} must not be empty.")

    for field_name, (lo, hi) in NUMERIC_RANGES.items():
        value = getattr(project, field_name)
        if not math.isfinite(value) or value < lo or value > hi:
            errors.append(f"{field_name}={value} is outside the allowed range [{lo}, {hi}].")

    if not project.categories:
        errors.append("At least one menu category is required.")
    else:
        for cat_name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' ratio {ratio} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category ratios sum to {total:.3f}; they must sum to 1.00.")

    for field_name, (lo, hi) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if math.isfinite(value) and (value < lo or value > hi):
            warnings.append(
                f"{field_name}={value} is outside the industry benchmark [{lo}, {hi}]."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%}; less than 10% of revenue "
            "remains as contribution. Please confirm the inputs."
        )

    monthly_revenue = project.estimated_monthly_revenue()
    fixed_costs = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    if monthly_revenue <= 0:
        warnings.append("Estimated monthly revenue is zero; check customers, conversion and price.")
    elif fixed_costs > monthly_revenue:
        warnings.append(
            "Fixed monthly costs (rent, labor, marketing) exceed estimated monthly revenue."
        )

    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are (0, 0); the location may not be set.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")

    return errors, warnings


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip())
    return cleaned or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON and return the written path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_filename(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from JSON. Relative names are resolved under PROJECTS_DIR."""
    candidate = Path(path)
    if not candidate.is_absolute() and not candidate.exists():
        candidate = PROJECTS_DIR / candidate
    with candidate.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List saved project JSON files."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
