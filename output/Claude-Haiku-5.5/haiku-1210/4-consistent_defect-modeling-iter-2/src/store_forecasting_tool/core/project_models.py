"""Project data model: fields, validation rules, industry benchmarks and JSON persistence."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
DAYS_PER_MONTH = 30
DEPRECIATION_MONTHS = 36

# Constructor parameters in entry order (also the order used for sensitivity listings).
PROJECT_FIELDS: Tuple[str, ...] = (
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

TEXT_FIELDS: Tuple[str, ...] = ("name", "city", "area", "business_circle_type")

NUMERIC_FIELDS = frozenset(
    f for f in PROJECT_FIELDS if f not in TEXT_FIELDS and f != "categories"
)


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range for a metric."""

    metric: str
    min_value: float
    max_value: float


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark: typical value and an acceptable band."""

    metric: str
    value: float
    low: float
    high: float


VALIDATION_RULES: Dict[str, ValidationRule] = {
    rule.metric: rule
    for rule in (
        ValidationRule("longitude", -180.0, 180.0),
        ValidationRule("latitude", -90.0, 90.0),
        ValidationRule("avg_item_price", 1.0, 500.0),
        ValidationRule("daily_customers", 1.0, 50000.0),
        ValidationRule("conversion_rate", 0.001, 1.0),
        ValidationRule("ingredient_cost_ratio", 0.05, 0.80),
        ValidationRule("packaging_cost_ratio", 0.0, 0.20),
        ValidationRule("monthly_rent", 0.0, 1_000_000.0),
        ValidationRule("monthly_labor_cost", 0.0, 1_000_000.0),
        ValidationRule("monthly_marketing_cost", 0.0, 1_000_000.0),
        ValidationRule("commission_rate", 0.0, 0.30),
        ValidationRule("platform_fee_rate", 0.0, 0.30),
        ValidationRule("initial_investment", 0.0, 10_000_000.0),
        ValidationRule("subsidy_rate", 0.0, 0.50),
        ValidationRule("price_elasticity", 0.0, 5.0),
        ValidationRule("category_influence_factor", 0.1, 3.0),
    )
}

BENCHMARKS: Dict[str, BenchmarkValue] = {
    bench.metric: bench
    for bench in (
        BenchmarkValue("ingredient_cost_ratio", 0.32, 0.28, 0.36),
        BenchmarkValue("packaging_cost_ratio", 0.04, 0.02, 0.06),
        BenchmarkValue("commission_rate", 0.18, 0.10, 0.25),
        BenchmarkValue("platform_fee_rate", 0.02, 0.00, 0.06),
        BenchmarkValue("conversion_rate", 0.20, 0.10, 0.35),
    )
}


def _to_float(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"field '{field}' must be numeric, got {value!r}") from exc


def parse_category_text(text: Any) -> Dict[str, float]:
    """Parse category proportions from 'name:ratio' text, a JSON object, or a dict.

    Ratios given above 1 but at most 100 are treated as percentages.
    """
    if text is None:
        return {}
    if isinstance(text, dict):
        items = list(text.items())
    else:
        raw = str(text).strip()
        if not raw:
            return {}
        if raw.startswith("{"):
            items = list(json.loads(raw).items())
        else:
            items = []
            for part in re.split(r"[;,]", raw):
                part = part.strip()
                if not part:
                    continue
                if ":" not in part:
                    raise ValueError(f"invalid category entry '{part}', expected name:ratio")
                name, ratio = part.rsplit(":", 1)
                items.append((name, ratio))
    result: Dict[str, float] = {}
    for name, ratio in items:
        key = str(name).strip()
        if not key:
            raise ValueError("category name must not be empty")
        value = _to_float(ratio, f"categories[{key}]")
        if 1.0 < value <= 100.0:
            value /= 100.0
        result[key] = value
    return result


def _normalise_categories(categories: Any) -> Dict[str, float]:
    if isinstance(categories, str):
        return parse_category_text(categories)
    return {
        str(key).strip(): _to_float(value, "categories")
        for key, value in dict(categories or {}).items()
    }


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_file_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name)).strip("_")
    return stem or "project"


def list_project_files() -> List[Path]:
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))


class Project:
    """A chain-store project: location, category mix, cost parameters and forecast settings."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: Dict[str, float],
        avg_item_price: float,
        daily_customers: float,
        conversion_rate: float,
        ingredient_cost_ratio: float,
        packaging_cost_ratio: float,
        monthly_rent: float,
        monthly_labor_cost: float,
        monthly_marketing_cost: float,
        commission_rate: float,
        platform_fee_rate: float,
        initial_investment: float,
    ) -> None:
        self.id: str = str(uuid.uuid4())
        self.name: str = str(name).strip()
        self.city: str = str(city).strip()
        self.area: str = str(area).strip()
        self.business_circle_type: str = str(business_circle_type).strip()
        self.longitude: float = _to_float(longitude, "longitude")
        self.latitude: float = _to_float(latitude, "latitude")
        self.categories: Dict[str, float] = _normalise_categories(categories)
        self.avg_item_price: float = _to_float(avg_item_price, "avg_item_price")
        self.daily_customers: float = _to_float(daily_customers, "daily_customers")
        self.conversion_rate: float = _to_float(conversion_rate, "conversion_rate")
        self.ingredient_cost_ratio: float = _to_float(ingredient_cost_ratio, "ingredient_cost_ratio")
        self.packaging_cost_ratio: float = _to_float(packaging_cost_ratio, "packaging_cost_ratio")
        self.monthly_rent: float = _to_float(monthly_rent, "monthly_rent")
        self.monthly_labor_cost: float = _to_float(monthly_labor_cost, "monthly_labor_cost")
        self.monthly_marketing_cost: float = _to_float(monthly_marketing_cost, "monthly_marketing_cost")
        self.commission_rate: float = _to_float(commission_rate, "commission_rate")
        self.platform_fee_rate: float = _to_float(platform_fee_rate, "platform_fee_rate")
        self.initial_investment: float = _to_float(initial_investment, "initial_investment")

        # Forecasting settings adjustable from the CLI (not constructor parameters).
        self.subsidy_rate: float = DEFAULT_SUBSIDY_RATE
        self.price_elasticity: float = DEFAULT_PRICE_ELASTICITY
        self.category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR

        now = _now()
        self.created_at: str = now
        self.last_modified_at: str = now
        self.file_path: Optional[str] = None

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"

    # ------------------------------------------------------------------ validation
    def validate(self) -> Tuple[List[str], List[str]]:
        """Return (errors, warnings). Errors block analysis; warnings are consistency prompts."""
        errors: List[str] = []
        warnings: List[str] = []

        for field_name in TEXT_FIELDS:
            if not getattr(self, field_name):
                errors.append(f"'{field_name}' must not be empty")

        for metric, rule in VALIDATION_RULES.items():
            value = float(getattr(self, metric))
            if not (rule.min_value <= value <= rule.max_value):
                errors.append(
                    f"{metric}={value} is outside the allowed range "
                    f"[{rule.min_value}, {rule.max_value}]"
                )

        if not self.categories:
            errors.append("at least one category proportion is required")
        else:
            for category, ratio in self.categories.items():
                if not 0.0 <= ratio <= 1.0:
                    errors.append(f"category '{category}' proportion {ratio} must be within [0, 1]")
            total = sum(self.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(f"category proportions sum to {total:.1%}, expected 100%")

        cost_ratio = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if cost_ratio >= 0.9:
            errors.append(
                f"ingredient, packaging, commission and platform fee ratios total {cost_ratio:.1%}, "
                "leaving almost no margin"
            )
        elif cost_ratio >= 0.7:
            warnings.append(f"variable cost ratios total {cost_ratio:.1%}, which is very high")

        for metric, bench in BENCHMARKS.items():
            value = float(getattr(self, metric))
            if value < bench.low or value > bench.high:
                warnings.append(
                    f"{metric}={value:.3f} is outside the industry benchmark band "
                    f"{bench.low:.2f}-{bench.high:.2f} (typical {bench.value:.2f})"
                )

        if self.subsidy_rate > 0.10:
            warnings.append(
                f"platform subsidy rate {self.subsidy_rate:.1%} is high; "
                "check whether the subsidy is sustainable"
            )
        if self.conversion_rate > 0.5 and self.daily_customers < 100:
            warnings.append("high conversion rate on a small customer flow is unusual; please verify")
        if self.initial_investment == 0:
            warnings.append("initial investment is zero; payback period will be reported as 0")
        return errors, warnings

    # ------------------------------------------------------------------ persistence
    def touch(self) -> None:
        self.last_modified_at = _now()

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"id": self.id}
        for field_name in PROJECT_FIELDS:
            data[field_name] = getattr(self, field_name)
        data.update(
            {
                "subsidy_rate": self.subsidy_rate,
                "price_elasticity": self.price_elasticity,
                "category_influence_factor": self.category_influence_factor,
                "created_at": self.created_at,
                "last_modified_at": self.last_modified_at,
            }
        )
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Project":
        missing = [f for f in PROJECT_FIELDS if f not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        project = cls(**{f: data[f] for f in PROJECT_FIELDS})
        project.id = str(data.get("id") or project.id)
        project.subsidy_rate = _to_float(data.get("subsidy_rate", DEFAULT_SUBSIDY_RATE), "subsidy_rate")
        project.price_elasticity = _to_float(
            data.get("price_elasticity", DEFAULT_PRICE_ELASTICITY), "price_elasticity"
        )
        project.category_influence_factor = _to_float(
            data.get("category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR),
            "category_influence_factor",
        )
        project.created_at = str(data.get("created_at", project.created_at))
        project.last_modified_at = str(data.get("last_modified_at", project.last_modified_at))
        return project

    def save(self, path: Optional[Path] = None) -> Path:
        """Save the project as JSON. Default location: src/data/projects/<name>.json."""
        target = Path(path) if path else PROJECTS_DIR / f"{safe_file_stem(self.name)}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        self.touch()
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        self.file_path = str(target)
        return target

    @classmethod
    def load(cls, path: Path) -> "Project":
        target = Path(path)
        data = json.loads(target.read_text(encoding="utf-8"))
        project = cls.from_dict(data)
        project.file_path = str(target)
        return project
