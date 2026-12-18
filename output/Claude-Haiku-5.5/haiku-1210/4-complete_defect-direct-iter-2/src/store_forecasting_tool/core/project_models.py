"""Project data model: validation, JSON persistence and parsing helpers."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

# Valid ranges for numeric project fields (inclusive).
NUMERIC_RANGES = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1000000000.0),
}

# Industry-standard benchmark ranges used for validation and reporting.
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.08, 0.25),
    "platform_fee_rate": (0.00, 0.06),
    "rent_to_revenue": (0.06, 0.12),
    "labor_to_revenue": (0.20, 0.30),
    "marketing_to_revenue": (0.03, 0.08),
    "gross_profit_margin": (0.40, 0.60),
    "payback_period_months": (0.0, 24.0),
}

BENCHMARK_INPUTS = (
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

BUSINESS_CIRCLE_TYPES = (
    "commercial",
    "office",
    "residential",
    "campus",
    "tourist",
    "transport_hub",
    "community",
)


def _as_float(value) -> float | None:
    """Convert a value to float, returning None when it is not a usable number."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number):
        return None
    return number


def _safe_filename(name: str) -> str:
    """Turn a project name into a filesystem-friendly stem."""
    cleaned = re.sub(r"[^\w\-]+", "_", str(name), flags=re.UNICODE).strip("_")
    return cleaned or "project"


def parse_categories(text) -> dict[str, float]:
    """Parse a category mix such as ``main:0.5;side:0.3;drink:0.2`` or a JSON object."""
    if isinstance(text, dict):
        raw = text
    else:
        content = str(text).strip()
        if not content:
            raise ValueError("category mix is empty")
        if content.startswith("{"):
            try:
                raw = json.loads(content)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid category JSON: {exc}") from None
        else:
            raw = {}
            for part in re.split(r"[;,]", content):
                part = part.strip()
                if not part:
                    continue
                if ":" not in part:
                    raise ValueError(f"invalid category entry '{part}', expected name:ratio")
                key, value = part.split(":", 1)
                raw[key.strip()] = value.strip()
    if not raw:
        raise ValueError("category mix is empty")
    result: dict[str, float] = {}
    for key, value in raw.items():
        name = str(key).strip()
        if not name:
            raise ValueError("category name must not be empty")
        number = _as_float(value)
        if number is None:
            raise ValueError(f"category ratio for '{name}' must be a number")
        result[name] = number
    return result


def list_saved_projects() -> list[str]:
    """Return the names (file stems) of all project files stored under PROJECTS_DIR."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(path.stem for path in PROJECTS_DIR.glob("*.json"))


@dataclass(kw_only=True)
class Project:
    """A store project with location, category mix and cost parameters."""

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

    def validate(self) -> list[str]:
        """Run range checks and logical consistency checks.

        Each returned message starts with ``ERROR:`` (invalid input) or ``WARN:`` (prompt).
        """
        issues: list[str] = []

        for text_field in ("name", "city", "area", "business_circle_type"):
            if not str(getattr(self, text_field) or "").strip():
                issues.append(f"ERROR: {text_field} must not be empty")

        for key, (low, high) in NUMERIC_RANGES.items():
            number = _as_float(getattr(self, key))
            if number is None:
                issues.append(f"ERROR: {key} must be a number")
                continue
            if not low <= number <= high:
                issues.append(f"ERROR: {key}={number} is outside the allowed range [{low}, {high}]")

        if not isinstance(self.categories, dict) or not self.categories:
            issues.append("ERROR: categories must contain at least one category")
        else:
            ratios = {key: _as_float(value) for key, value in self.categories.items()}
            if any(value is None for value in ratios.values()):
                issues.append("ERROR: category ratios must be numbers")
            else:
                if any(value < 0 or value > 1 for value in ratios.values()):
                    issues.append("ERROR: each category ratio must be between 0 and 1")
                total = sum(ratios.values())
                if abs(total - 1.0) > 0.01:
                    issues.append(
                        f"WARN: category ratios sum to {total:.2f}; they will be normalised to 1"
                    )

        if self.business_circle_type.strip().lower() not in BUSINESS_CIRCLE_TYPES:
            issues.append(
                "WARN: unrecognised business district type; a location factor of 1.0 will be used"
            )

        for key in BENCHMARK_INPUTS:
            value = _as_float(getattr(self, key))
            if value is None:
                continue
            low, high = INDUSTRY_BENCHMARKS[key]
            if not low <= value <= high:
                issues.append(
                    f"WARN: {key} {value:.1%} is outside the industry benchmark "
                    f"{low:.0%}-{high:.0%}"
                )

        cost_ratio = sum(_as_float(getattr(self, key)) or 0.0 for key in BENCHMARK_INPUTS)
        if cost_ratio >= 0.8:
            issues.append(
                f"WARN: variable cost ratios total {cost_ratio:.0%} of item price; "
                "little contribution margin remains"
            )

        conversion = _as_float(self.conversion_rate)
        if conversion is not None and conversion > 0.5:
            issues.append(f"WARN: conversion rate {conversion:.0%} is unusually high")

        investment = _as_float(self.initial_investment)
        if investment is not None and investment == 0:
            issues.append("WARN: initial investment is zero; payback period will be 0 months")

        return issues

    def normalized_categories(self) -> dict[str, float]:
        """Return category ratios normalised so that they sum to 1."""
        values = {key: max(0.0, _as_float(value) or 0.0) for key, value in self.categories.items()}
        total = sum(values.values())
        if total <= 0:
            if not values:
                return {}
            equal = 1.0 / len(values)
            return {key: equal for key in values}
        return {key: value / total for key, value in values.items()}

    def to_dict(self) -> dict:
        """Return the project as a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        """Build a project from a mapping, converting and checking field types."""
        if not isinstance(data, dict):
            raise ValueError("project data must be a mapping")
        names = [item.name for item in fields(cls)]
        missing = [name for name in names if name not in data]
        if missing:
            raise ValueError(f"missing project fields: {', '.join(missing)}")
        kwargs = {}
        for name in names:
            value = data[name]
            if name in NUMERIC_RANGES:
                number = _as_float(value)
                if number is None:
                    raise ValueError(f"field '{name}' must be a number, got {value!r}")
                kwargs[name] = number
            elif name == "categories":
                kwargs[name] = parse_categories(value)
            else:
                kwargs[name] = str(value).strip()
        return cls(**kwargs)

    def save(self, directory: Path | None = None) -> Path:
        """Save the project as JSON under PROJECTS_DIR (or the given directory)."""
        target_dir = Path(directory) if directory is not None else PROJECTS_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        path = target_dir / f"{_safe_filename(self.name)}.json"
        path.write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path

    @classmethod
    def load(cls, name_or_path) -> "Project":
        """Load a project from a JSON file path or from a saved project name."""
        candidate = Path(str(name_or_path))
        if candidate.is_file():
            path = candidate
        else:
            path = PROJECTS_DIR / f"{_safe_filename(str(name_or_path))}.json"
        if not path.exists():
            raise FileNotFoundError(f"project file not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data)
