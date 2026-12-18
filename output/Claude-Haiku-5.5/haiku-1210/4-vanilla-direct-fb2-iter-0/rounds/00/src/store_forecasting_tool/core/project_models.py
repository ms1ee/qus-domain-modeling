"""Project data model, input validation, industry benchmarks and JSON persistence."""
from __future__ import annotations

import json
import math
import re
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV = DATA_DIR / "template.csv"

# Industry benchmark ranges (min, max) for critical metrics.
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.35),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.05, 0.18),
    "platform_fee_rate": (0.00, 0.06),
    "conversion_rate": (0.30, 0.60),
}

# Valid ranges (min, max) for numeric inputs.
VALID_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1_000_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.1, 5.0),
}

NUMERIC_FIELDS: Tuple[str, ...] = tuple(VALID_RANGES.keys())
TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def parse_categories_text(text: str) -> Dict[str, float]:
    """Parse text such as 'meal:0.5,drink:30%,snack=0.2' into a category ratio dict."""
    result: Dict[str, float] = {}
    if not text:
        return result
    for part in re.split(r"[,;|]", text):
        part = part.strip()
        if not part:
            continue
        match = re.match(r"^(.+?)\s*[:=]\s*([0-9.]+)\s*(%?)$", part)
        if not match:
            raise ValueError(
                "Invalid category entry '%s'. Use name:ratio, e.g. meal:0.5" % part
            )
        value = float(match.group(2))
        if match.group(3) or value > 1.0:
            value /= 100.0
        result[match.group(1).strip()] = value
    return result


@dataclass
class Project:
    """A chain-store project. Categories map category name -> ratio (sums to 1)."""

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

    def validate(self) -> Tuple[List[str], List[str]]:
        """Return (errors, warnings). Errors make the project invalid."""
        errors: List[str] = []
        warnings: List[str] = []

        for text_field in TEXT_FIELDS:
            if not str(getattr(self, text_field, "")).strip():
                errors.append("%s must not be empty." % text_field)

        for num_field, (lo, hi) in VALID_RANGES.items():
            value = getattr(self, num_field)
            if not _is_number(value):
                errors.append("%s must be a finite number." % num_field)
                continue
            if not lo <= float(value) <= hi:
                errors.append(
                    "%s=%s is outside the valid range [%s, %s]." % (num_field, value, lo, hi)
                )

        if not self.categories:
            errors.append("At least one category is required.")
        else:
            for cat_name, ratio in self.categories.items():
                if not _is_number(ratio) or not 0.0 <= float(ratio) <= 1.0:
                    errors.append("Category '%s' ratio must be within [0, 1]." % cat_name)
            total = sum(float(v) for v in self.categories.values() if _is_number(v))
            if abs(total - 1.0) > 0.01:
                errors.append(
                    "Category ratios sum to %.3f; they must sum to 1.0." % total
                )

        # Logical consistency prompts.
        if _is_number(self.ingredient_cost_ratio) and _is_number(self.packaging_cost_ratio):
            if self.ingredient_cost_ratio + self.packaging_cost_ratio >= 1.0:
                errors.append("Ingredient + packaging cost ratios reach 100% or more of revenue.")
            elif self.ingredient_cost_ratio + self.packaging_cost_ratio >= 0.6:
                warnings.append(
                    "Ingredient + packaging cost ratios are very high (>= 60% of revenue)."
                )
        if _is_number(self.commission_rate) and _is_number(self.platform_fee_rate):
            if self.commission_rate + self.platform_fee_rate > 0.4:
                warnings.append("Channel commission + platform fee exceeds 40% of revenue.")
        if _is_number(self.initial_investment) and self.initial_investment == 0:
            warnings.append("Initial investment is zero; payback period will be reported as 0.")
        if _is_number(self.platform_subsidy_rate) and self.platform_subsidy_rate > 0.2:
            warnings.append("Platform subsidy rate above 20% is unusually high.")

        warnings.extend(self.benchmark_warnings())
        return errors, warnings

    def benchmark_warnings(self) -> List[str]:
        """Compare critical metrics with industry benchmark ranges."""
        messages: List[str] = []
        for key, (lo, hi) in BENCHMARKS.items():
            value = getattr(self, key, None)
            if not _is_number(value):
                continue
            if value < lo:
                messages.append(
                    "%s=%.3f is below the industry benchmark (%.2f-%.2f)." % (key, value, lo, hi)
                )
            elif value > hi:
                messages.append(
                    "%s=%.3f is above the industry benchmark (%.2f-%.2f)." % (key, value, lo, hi)
                )
        return messages

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        kwargs: Dict[str, Any] = {}
        for field_def in fields(cls):
            if field_def.name in data:
                value = data[field_def.name]
            elif field_def.default is not MISSING or field_def.default_factory is not MISSING:
                continue
            else:
                raise ValueError("Missing project field: %s" % field_def.name)
            if field_def.name == "categories":
                value = {str(k): float(v) for k, v in dict(value).items()}
            elif field_def.name in NUMERIC_FIELDS:
                value = float(value)
            else:
                value = str(value)
            kwargs[field_def.name] = value
        return cls(**kwargs)


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", name.strip(), flags=re.UNICODE)
    return cleaned or "project"


def project_file_path(name: str, directory: Optional[Path] = None) -> Path:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    return base / ("%s.json" % _safe_filename(name))


def save_project(project: Project, directory: Optional[Path] = None) -> Path:
    """Save a project as JSON under src/data/projects/ (or the given directory)."""
    errors, _ = project.validate()
    if errors:
        raise ValueError("Cannot save an invalid project: " + "; ".join(errors))
    path = project_file_path(project.name, directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(project.to_dict(), handle, ensure_ascii=False, indent=2)
    return path


def load_project(name_or_path: str, directory: Optional[Path] = None) -> Project:
    """Load a project by name (from the projects directory) or by JSON file path."""
    candidate = Path(name_or_path)
    if candidate.suffix.lower() == ".json" and candidate.exists():
        path = candidate
    else:
        path = project_file_path(name_or_path, directory)
    if not path.exists():
        raise FileNotFoundError("Project file not found: %s" % path)
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    return Project.from_dict(data)


def list_projects(directory: Optional[Path] = None) -> List[str]:
    base = Path(directory) if directory is not None else PROJECTS_DIR
    if not base.exists():
        return []
    return sorted(p.stem for p in base.glob("*.json"))
