"""Input range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

from .project_models import Project

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "core business district",
    "commercial street",
    "office area",
    "university area",
    "residential area",
    "tourist area",
    "transport hub",
    "community",
)


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    industry_value: float
    min_value: float
    max_value: float

    def status(self, value: float) -> str:
        if math.isnan(value):
            return "Not available"
        if math.isinf(value):
            return "Above range" if value > 0 else "Below range"
        if value < self.min_value:
            return "Below range"
        if value > self.max_value:
            return "Above range"
        return "Within range"


BENCHMARKS: Dict[str, Benchmark] = {
    "gross_profit_margin": Benchmark("gross_profit_margin", 0.65, 0.55, 0.75),
    "contribution_margin_rate": Benchmark("contribution_margin_rate", 0.45, 0.35, 0.60),
    "net_profit_margin": Benchmark("net_profit_margin", 0.10, 0.05, 0.20),
    "payback_period_months": Benchmark("payback_period_months", 18.0, 6.0, 24.0),
    "ingredient_cost_share": Benchmark("ingredient_cost_share", 0.30, 0.25, 0.35),
    "labor_cost_share": Benchmark("labor_cost_share", 0.20, 0.15, 0.25),
    "rent_cost_share": Benchmark("rent_cost_share", 0.08, 0.05, 0.12),
}


def benchmark_status(metric_name: str, value: float) -> str:
    """Compare a KPI value with its industry benchmark range."""
    benchmark = BENCHMARKS.get(metric_name)
    if benchmark is None:
        return "No benchmark"
    return benchmark.status(float(value))


def _check_range(errors: List[str], label: str, value: float, low: float, high: float) -> None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be a number (got {value!r}).")
        return
    if math.isnan(number) or number < low or number > high:
        errors.append(f"{label} must be between {low} and {high} (got {value}).")


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project.

    Errors are range violations that block analysis; warnings are logical
    consistency prompts or benchmark-related notes.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    if not str(project.city).strip():
        errors.append("City must not be empty.")
    if not str(project.area).strip():
        errors.append("Area (region) must not be empty.")

    _check_range(errors, "Longitude", project.longitude, -180.0, 180.0)
    _check_range(errors, "Latitude", project.latitude, -90.0, 90.0)
    _check_range(errors, "Average item price", project.avg_item_price, 0.01, 1000.0)
    _check_range(errors, "Daily customers", project.daily_customers, 0.0, 100000.0)
    _check_range(errors, "Conversion rate", project.conversion_rate, 0.0, 1.0)
    if isinstance(project.conversion_rate, (int, float)) and project.conversion_rate > 0.6:
        warnings.append("Conversion rate above 60% is unusually high; please verify.")

    for label, value in (
        ("Ingredient cost ratio", project.ingredient_cost_ratio),
        ("Packaging cost ratio", project.packaging_cost_ratio),
        ("Commission rate", project.commission_rate),
        ("Platform fee rate", project.platform_fee_rate),
    ):
        _check_range(errors, label, value, 0.0, 1.0)

    for label, value in (
        ("Monthly rent", project.monthly_rent),
        ("Monthly labor cost", project.monthly_labor_cost),
        ("Monthly marketing cost", project.monthly_marketing_cost),
    ):
        _check_range(errors, label, value, 0.0, 1e9)

    _check_range(errors, "Initial investment", project.initial_investment, 0.01, 1e9)
    _check_range(errors, "Platform subsidy rate", project.platform_subsidy_rate, 0.0, 0.5)
    _check_range(errors, "Price elasticity coefficient", project.price_elasticity_coefficient, 0.0, 10.0)
    _check_range(errors, "Category influence factor", project.category_influence_factor, 0.5, 2.0)

    if not project.categories:
        errors.append("At least one category must be defined.")
    else:
        for category_name, ratio in project.categories.items():
            _check_range(errors, f"Category '{category_name}' proportion", ratio, 0.0, 1.0)
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.3f}; expected 1.000.")

    variable_share = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_share >= 1.0:
        errors.append("Variable cost ratios (ingredient, packaging, commission, platform fee) must total less than 100%.")
    elif variable_share > 0.6:
        warnings.append(f"Variable cost ratios total {variable_share:.0%}, leaving little contribution margin.")

    if str(project.business_circle_type).strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business district type is not a standard value; location factor defaults to 1.0. "
            f"Known types: {', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}."
        )

    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy above 20% is rarely sustainable; please verify.")

    return errors, warnings


def ensure_valid(project: Project) -> List[str]:
    """Raise ValueError if the project has range errors; return warnings otherwise."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("\n".join(errors))
    return warnings
