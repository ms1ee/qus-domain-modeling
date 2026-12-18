"""Core data models: projects, validation rules, benchmarks and cost tiers."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

# <task root>/src
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

DEFAULT_PLATFORM_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
CATEGORY_SUM_TOLERANCE = 0.01

BUSINESS_CIRCLE_TYPES = (
    "core_commercial",
    "commercial",
    "transport_hub",
    "tourist",
    "office",
    "campus",
    "residential",
    "other",
)

# Parameters that can be adjusted and analysed for sensitivity, in entry order.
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

NUMERIC_FIELDS = PARAMETER_ORDER + ("longitude", "latitude")


@dataclass
class ValidationRule:
    parameterName: str
    minValue: float
    maxValue: float


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("avg_item_price", 1.0, 500.0),
    ValidationRule("daily_customers", 0.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 10_000_000.0),
    ValidationRule("monthly_labor_cost", 0.0, 10_000_000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 10_000_000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.5),
    ValidationRule("initial_investment", 0.0, 100_000_000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5),
    ValidationRule("price_elasticity", 0.0, 5.0),
    ValidationRule("category_influence_factor", 0.1, 3.0),
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
)

RULES_BY_NAME: dict[str, ValidationRule] = {r.parameterName: r for r in VALIDATION_RULES}


@dataclass
class BenchmarkValue:
    metricName: str
    value: float


BENCHMARKS: tuple[BenchmarkValue, ...] = (
    BenchmarkValue("gross_profit_margin", 0.60),
    BenchmarkValue("ingredient_cost_ratio", 0.32),
    BenchmarkValue("packaging_cost_ratio", 0.04),
    BenchmarkValue("labor_cost_ratio", 0.25),
    BenchmarkValue("rent_cost_ratio", 0.10),
    BenchmarkValue("conversion_rate", 0.30),
    BenchmarkValue("payback_period_months", 24.0),
)


def get_benchmark(metric_name: str) -> float:
    """Return the industry benchmark value for a metric."""
    for bench in BENCHMARKS:
        if bench.metricName == metric_name:
            return bench.value
    raise KeyError(f"Unknown benchmark metric: {metric_name}")


@dataclass
class CostTier:
    thresholdQuantity: float
    discountRate: float


def parse_ratio(text: Any) -> float:
    """Parse a ratio such as '0.3', '30%' or '30' (interpreted as percent when > 1)."""
    if isinstance(text, (int, float)):
        return float(text)
    raw = str(text).strip().replace(",", "")
    if raw == "":
        raise ValueError("empty numeric value")
    if raw.endswith("%"):
        return float(raw[:-1]) / 100.0
    return float(raw)


def parse_category_text(text: str) -> dict[str, float]:
    """Parse 'Name:0.5, Other:0.5' (also ';' separated) into a category dict."""
    result: dict[str, float] = {}
    for item in re.split(r"[,;]", text or ""):
        item = item.strip()
        if not item:
            continue
        if ":" not in item:
            raise ValueError(f"Invalid category entry '{item}'; use name:proportion")
        name, value = item.rsplit(":", 1)
        result[name.strip()] = parse_ratio(value)
    if not result:
        raise ValueError("No categories provided.")
    return result


def _safe_stem(name: str) -> str:
    stem = re.sub(r"[^\w\-]+", "_", str(name).strip())
    return stem or "project"


class Project:
    """A store planning project: location, categories, cost parameters and model settings."""

    def __init__(
        self,
        name: str,
        city: str,
        area: str,
        business_circle_type: str,
        longitude: float,
        latitude: float,
        categories: dict[str, float],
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
        platform_subsidy_rate: float = DEFAULT_PLATFORM_SUBSIDY_RATE,
        price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
        category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        project_id: Optional[str] = None,
        file_path: Optional[str] = None,
        created_at: Optional[datetime] = None,
        last_saved_at: Optional[datetime] = None,
    ) -> None:
        self.id = project_id or uuid.uuid4().hex
        self.name = str(name)
        self.city = str(city)
        self.area = str(area)
        self.business_circle_type = str(business_circle_type)
        self.longitude = float(longitude)
        self.latitude = float(latitude)
        self.categories = {str(k): float(v) for k, v in dict(categories).items()}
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
        self.platform_subsidy_rate = float(platform_subsidy_rate)
        self.price_elasticity = float(price_elasticity)
        self.category_influence_factor = float(category_influence_factor)
        self.file_path = file_path
        self.created_at = created_at or datetime.now()
        self.last_saved_at = last_saved_at

    @property
    def region(self) -> str:
        """The region is stored in the ``area`` field."""
        return self.area

    # ------------------------------------------------------------------ validation
    def validate(self) -> tuple[list[str], list[str]]:
        """Return (errors, warnings) after range checks and logical consistency checks."""
        errors: list[str] = []
        warnings: list[str] = []

        if not self.name.strip():
            errors.append("Project name must not be empty.")
        if not self.city.strip():
            errors.append("City must not be empty.")
        if not self.area.strip():
            errors.append("Region (area) must not be empty.")
        if self.business_circle_type not in BUSINESS_CIRCLE_TYPES:
            warnings.append(
                f"Unknown business circle type '{self.business_circle_type}'; "
                "a neutral location factor of 1.0 will be used."
            )

        for rule in VALIDATION_RULES:
            value = getattr(self, rule.parameterName)
            if not (rule.minValue <= value <= rule.maxValue):
                errors.append(
                    f"{rule.parameterName}={value} is outside the allowed range "
                    f"[{rule.minValue}, {rule.maxValue}]."
                )

        if not self.categories:
            errors.append("At least one category is required.")
        else:
            for cat_name, proportion in self.categories.items():
                if not (0.0 <= proportion <= 1.0):
                    errors.append(f"Category '{cat_name}' proportion {proportion} must be within [0, 1].")
            total = sum(self.categories.values())
            if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
                errors.append(f"Category proportions must sum to 1.0 (current sum {total:.3f}).")

        cost_share = (
            self.ingredient_cost_ratio
            + self.packaging_cost_ratio
            + self.commission_rate
            + self.platform_fee_rate
        )
        if cost_share >= 1.0:
            errors.append(
                f"Variable cost ratios sum to {cost_share:.2f}, which leaves no margin."
            )
        elif cost_share >= 0.8:
            warnings.append(f"Variable cost ratios sum to {cost_share:.2f}; margins will be very thin.")

        if self.ingredient_cost_ratio > get_benchmark("ingredient_cost_ratio") * 1.3:
            warnings.append("Ingredient cost ratio is well above the industry benchmark.")
        if self.packaging_cost_ratio > get_benchmark("packaging_cost_ratio") * 2:
            warnings.append("Packaging cost ratio is well above the industry benchmark.")
        if self.conversion_rate < get_benchmark("conversion_rate"):
            warnings.append("In-store conversion rate is below the industry benchmark.")
        if self.initial_investment == 0:
            warnings.append("No initial investment entered; payback period cannot be meaningfully assessed.")
        return errors, warnings

    # ------------------------------------------------------------- serialisation
    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "name": self.name,
            "city": self.city,
            "area": self.area,
            "business_circle_type": self.business_circle_type,
            "longitude": self.longitude,
            "latitude": self.latitude,
            "categories": dict(self.categories),
        }
        for field_name in PARAMETER_ORDER:
            data[field_name] = getattr(self, field_name)
        data["created_at"] = self.created_at.isoformat() if self.created_at else None
        data["last_saved_at"] = self.last_saved_at.isoformat() if self.last_saved_at else None
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        def _dt(value: Any) -> Optional[datetime]:
            return datetime.fromisoformat(value) if value else None

        kwargs: dict[str, Any] = {
            "name": data["name"],
            "city": data["city"],
            "area": data["area"],
            "business_circle_type": data["business_circle_type"],
            "longitude": data["longitude"],
            "latitude": data["latitude"],
            "categories": data["categories"],
        }
        for field_name in PARAMETER_ORDER:
            if field_name in data:
                kwargs[field_name] = data[field_name]
        required_keys = (
            "avg_item_price", "daily_customers", "conversion_rate", "ingredient_cost_ratio",
            "packaging_cost_ratio", "monthly_rent", "monthly_labor_cost", "monthly_marketing_cost",
            "commission_rate", "platform_fee_rate", "initial_investment",
        )
        missing = [k for k in required_keys if k not in data]
        if missing:
            raise ValueError(f"Project file is missing fields: {', '.join(missing)}")
        return cls(
            project_id=data.get("id"),
            created_at=_dt(data.get("created_at")),
            last_saved_at=_dt(data.get("last_saved_at")),
            **kwargs,
        )

    def save(self, path: Optional[str | Path] = None) -> Path:
        """Save the project as JSON. Defaults to src/data/projects/<name>.json."""
        target = Path(path) if path else PROJECTS_DIR / f"{_safe_stem(self.name)}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        self.last_saved_at = datetime.now()
        target.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        self.file_path = str(target.resolve())
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Project":
        target = Path(path)
        data = json.loads(target.read_text(encoding="utf-8"))
        project = cls.from_dict(data)
        project.file_path = str(target.resolve())
        return project

    def __repr__(self) -> str:
        return f"Project(name={self.name!r}, city={self.city!r}, area={self.area!r})"


def list_project_files() -> list[Path]:
    """Return the JSON project files available under src/data/projects/."""
    if not PROJECTS_DIR.exists():
        return []
    return sorted(PROJECTS_DIR.glob("*.json"))
