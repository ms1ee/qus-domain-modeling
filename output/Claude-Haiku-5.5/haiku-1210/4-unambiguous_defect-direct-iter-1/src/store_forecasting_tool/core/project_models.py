"""Project data model with validation, benchmark checks and JSON persistence."""

from __future__ import annotations

import json
import re
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DEFAULT_DEPRECIATION_MONTHS = 60

# Location factor applied to exposure (passers-by) by business circle type.
BUSINESS_CIRCLE_FACTORS: dict[str, float] = {
    "core_commercial": 1.20,
    "transport_hub": 1.15,
    "tourist": 1.10,
    "office": 1.05,
    "university": 1.00,
    "community": 0.95,
    "residential": 0.90,
}

# Industry-standard indicative benchmark ranges (low, high).
BENCHMARKS: dict[str, tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.10),
    "conversion_rate": (0.20, 0.60),
    "platform_subsidy_rate": (0.00, 0.10),
}

RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
    "platform_subsidy_rate",
)
NON_NEGATIVE_FIELDS = (
    "daily_customers",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "initial_investment",
    "price_elasticity",
)
STRING_FIELDS = ("name", "city", "area", "business_circle_type")
INVALID_NAME_CHARS = '\\/:*?"<>|'


def normalize_category_ratios(categories: dict[str, float]) -> dict[str, float]:
    """Convert percentage-style category values (sum > 1.5) into fractions."""
    total = sum(categories.values())
    if total > 1.5:
        return {k: v / 100.0 for k, v in categories.items()}
    return dict(categories)


def parse_category_text(text: str) -> dict[str, float]:
    """Parse ``"main:0.5,side:0.3,drink:0.2"`` into a category ratio dict."""
    result: dict[str, float] = {}
    for part in re.split(r"[,;|]", text):
        part = part.strip()
        if not part:
            continue
        pieces = re.split(r"[:=]", part, maxsplit=1)
        if len(pieces) != 2:
            raise ValueError(f"invalid category entry '{part}', use name:ratio")
        name, raw = pieces[0].strip(), pieces[1].strip()
        if not name:
            raise ValueError(f"empty category name in '{part}'")
        try:
            value = float(raw[:-1]) / 100.0 if raw.endswith("%") else float(raw)
        except ValueError as exc:
            raise ValueError(f"invalid category ratio '{raw}'") from exc
        result[name] = value
    return normalize_category_ratios(result)


def _coerce(name: str, value: Any) -> Any:
    if name in STRING_FIELDS:
        return str(value).strip()
    if name == "categories":
        if isinstance(value, str):
            return parse_category_text(value)
        return {str(k): float(v) for k, v in dict(value).items()}
    if name == "depreciation_months":
        return int(float(value))
    return float(value)


@dataclass
class Project:
    """A single store project: location, categories, cost and forecast inputs."""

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
    platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
    depreciation_months: int = DEFAULT_DEPRECIATION_MONTHS

    def validate(self) -> list[str]:
        """Run range checks (raise ValueError) and consistency/benchmark checks (returned as warnings)."""
        errors: list[str] = []
        warnings: list[str] = []

        if not self.name.strip():
            errors.append("Project name must not be empty.")
        if any(ch in self.name for ch in INVALID_NAME_CHARS):
            errors.append(f"Project name must not contain any of: {INVALID_NAME_CHARS}")

        for attr in RATIO_FIELDS:
            value = getattr(self, attr)
            if not 0.0 <= value <= 1.0:
                errors.append(f"{attr} must be within [0, 1], got {value}.")
        for attr in NON_NEGATIVE_FIELDS:
            if getattr(self, attr) < 0:
                errors.append(f"{attr} must not be negative, got {getattr(self, attr)}.")
        if self.avg_item_price <= 0:
            errors.append("avg_item_price must be greater than 0.")
        if not -180.0 <= self.longitude <= 180.0:
            errors.append("longitude must be within [-180, 180].")
        if not -90.0 <= self.latitude <= 90.0:
            errors.append("latitude must be within [-90, 90].")
        if self.category_influence_factor <= 0:
            errors.append("category_influence_factor must be greater than 0.")
        if self.depreciation_months <= 0:
            errors.append("depreciation_months must be greater than 0.")

        if not self.categories:
            errors.append("categories must contain at least one category.")
        else:
            for cname, ratio in self.categories.items():
                if not 0.0 <= ratio <= 1.0:
                    errors.append(f"category '{cname}' ratio must be within [0, 1], got {ratio}.")
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(f"Category proportions sum to {total:.1%}, expected 100%.")

        if self.business_circle_type not in BUSINESS_CIRCLE_FACTORS:
            warnings.append(
                f"Unknown business circle type '{self.business_circle_type}'; "
                "location factor 1.0 will be used."
            )

        for attr, (low, high) in BENCHMARKS.items():
            value = getattr(self, attr)
            if value < low or value > high:
                warnings.append(
                    f"{attr} = {value:.1%} is outside the industry benchmark {low:.0%}-{high:.0%}."
                )

        variable_total = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if variable_total >= 0.8:
            warnings.append(
                f"Variable cost ratios total {variable_total:.1%} of revenue, leaving very little margin; "
                "please check consistency."
            )
        if self.monthly_rent == 0:
            warnings.append("Monthly rent is zero; please confirm this is intended.")
        if self.initial_investment == 0:
            warnings.append("Initial investment is zero; payback period will be reported as 0.")

        if errors:
            raise ValueError("; ".join(errors))
        return warnings

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        kwargs: dict[str, Any] = {}
        missing: list[str] = []
        for field in fields(cls):
            if field.name not in data:
                if field.default is MISSING and field.default_factory is MISSING:  # type: ignore[misc]
                    missing.append(field.name)
                continue
            kwargs[field.name] = _coerce(field.name, data[field.name])
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        return cls(**kwargs)


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE)
    return stem or "project"


def save_project(project: Project, directory: str | Path | None = None) -> Path:
    """Save a project as JSON under the projects directory and return the file path."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{_safe_stem(project.name)}.json"
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(path: str | Path) -> Project:
    """Load a project from a JSON file."""
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("project file must contain a JSON object")
    return Project.from_dict(data)


def list_project_files(directory: str | Path | None = None) -> list[Path]:
    """List JSON project files in the projects directory."""
    target_dir = Path(directory) if directory else PROJECTS_DIR
    if not target_dir.exists():
        return []
    return sorted(target_dir.glob("*.json"))
