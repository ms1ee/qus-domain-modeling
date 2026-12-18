"""Project data model, validation rules and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import MISSING, asdict, dataclass, fields
from pathlib import Path
from typing import Any

SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

# Fields expressed as fractions of 1 (0.30 means 30%).
RATIO_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)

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
    "platform_subsidy_rate",
    "price_elasticity",
    "category_influence_factor",
)

CATEGORY_TOLERANCE = 0.01

# (low, high) industry benchmark ranges for critical metrics.
INDUSTRY_BENCHMARKS = {
    "ingredient_cost_ratio": (0.25, 0.40),
    "packaging_cost_ratio": (0.02, 0.08),
    "conversion_rate": (0.10, 0.60),
    "gross_profit_margin": (0.55, 0.75),
    "labor_cost_ratio": (0.10, 0.25),
    "rent_cost_ratio": (0.03, 0.12),
    "marketing_cost_ratio": (0.00, 0.08),
    "channel_cost_ratio": (0.00, 0.20),
    "payback_period_months": (6.0, 24.0),
    "safety_margin": (0.20, 1.00),
}


@dataclass
class Project:
    """A single chain-store project with location, category and cost parameters."""

    name: str
    city: str
    area: str
    business_circle_type: str
    longitude: float
    latitude: float
    categories: dict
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

    def __post_init__(self) -> None:
        self.name = str(self.name).strip()
        self.city = str(self.city).strip()
        self.area = str(self.area).strip()
        self.business_circle_type = str(self.business_circle_type).strip()
        for attr in NUMERIC_FIELDS:
            try:
                setattr(self, attr, float(getattr(self, attr)))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"'{attr}' must be a number") from exc
        if not isinstance(self.categories, dict) or not self.categories:
            raise ValueError("categories must be a non-empty mapping of name -> ratio")
        self.categories = {str(k).strip(): float(v) for k, v in self.categories.items()}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Project":
        known = {f.name for f in fields(cls)}
        missing = [f.name for f in fields(cls) if f.default is MISSING and f.name not in data]
        if missing:
            raise ValueError(f"project data is missing fields: {', '.join(missing)}")
        return cls(**{k: v for k, v in data.items() if k in known})


def _check_range(errors: list[str], label: str, value: float, low: float, high: float) -> None:
    if not (low <= value <= high):
        errors.append(f"{label} = {value:g} is outside the valid range [{low:g}, {high:g}]")


def _check_benchmark(warnings: list[str], label: str, value: float, key: str) -> None:
    low, high = INDUSTRY_BENCHMARKS[key]
    if not (low <= value <= high):
        warnings.append(
            f"{label} = {value:.3g} is outside the industry benchmark range [{low:g}, {high:g}]"
        )


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project. Errors make the project invalid."""
    errors: list[str] = []
    warnings: list[str] = []

    for label, value in (
        ("name", project.name),
        ("city", project.city),
        ("region", project.area),
        ("business district type", project.business_circle_type),
    ):
        if not value:
            errors.append(f"{label} must not be empty")

    _check_range(errors, "longitude", project.longitude, -180, 180)
    _check_range(errors, "latitude", project.latitude, -90, 90)
    _check_range(errors, "average item price", project.avg_item_price, 1, 500)
    _check_range(errors, "daily customers", project.daily_customers, 0, 100000)
    _check_range(errors, "conversion rate", project.conversion_rate, 0, 1)
    _check_range(errors, "ingredient cost ratio", project.ingredient_cost_ratio, 0, 1)
    _check_range(errors, "packaging cost ratio", project.packaging_cost_ratio, 0, 1)
    _check_range(errors, "commission rate", project.commission_rate, 0, 0.5)
    _check_range(errors, "platform fee rate", project.platform_fee_rate, 0, 0.5)
    _check_range(errors, "monthly rent", project.monthly_rent, 0, 1e9)
    _check_range(errors, "monthly labor cost", project.monthly_labor_cost, 0, 1e9)
    _check_range(errors, "monthly marketing cost", project.monthly_marketing_cost, 0, 1e9)
    _check_range(errors, "initial investment", project.initial_investment, 0, 1e9)
    _check_range(errors, "platform subsidy rate", project.platform_subsidy_rate, 0, 0.5)
    _check_range(errors, "price elasticity", project.price_elasticity, 0, 5)
    _check_range(errors, "category influence factor", project.category_influence_factor, 0.5, 2.0)

    for name, ratio in project.categories.items():
        _check_range(errors, f"category '{name}' share", ratio, 0, 1)
    total = sum(project.categories.values())
    if abs(total - 1.0) > CATEGORY_TOLERANCE:
        errors.append(f"category shares sum to {total:.3f}; they must sum to 1.00")

    # Benchmark comparisons and logical consistency prompts.
    _check_benchmark(warnings, "ingredient cost ratio", project.ingredient_cost_ratio, "ingredient_cost_ratio")
    _check_benchmark(warnings, "packaging cost ratio", project.packaging_cost_ratio, "packaging_cost_ratio")
    _check_benchmark(warnings, "conversion rate", project.conversion_rate, "conversion_rate")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.75:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.0%} of revenue; contribution margin will be thin"
        )
    if total > 0 and project.categories:
        dominant_name, dominant_share = max(
            ((n, r / total) for n, r in project.categories.items()), key=lambda item: item[1]
        )
        if dominant_share > 0.8:
            warnings.append(
                f"category '{dominant_name}' accounts for {dominant_share:.0%}; the menu is highly concentrated"
            )
    if project.platform_subsidy_rate > 0.10:
        warnings.append("platform subsidy rate above 10% is unusually high; check the assumption")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0 months")
    if project.daily_customers == 0:
        warnings.append("daily customers is zero; the forecast will predict no orders")

    return errors, warnings
