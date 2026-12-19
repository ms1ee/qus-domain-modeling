"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry reference range for a critical metric."""

    metric_name: str
    min_value: float
    max_value: float
    industry_standard: float


BENCHMARKS: Dict[str, BenchmarkValue] = {
    "conversion_rate": BenchmarkValue("conversion_rate", 0.10, 0.40, 0.25),
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.25, 0.35, 0.30),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.02, 0.06, 0.04),
    "commission_rate": BenchmarkValue("commission_rate", 0.00, 0.10, 0.05),
    "platform_fee_rate": BenchmarkValue("platform_fee_rate", 0.00, 0.06, 0.03),
    "subsidy_rate": BenchmarkValue("subsidy_rate", 0.00, 0.20, 0.05),
    "price_elasticity_coefficient": BenchmarkValue("price_elasticity_coefficient", 0.5, 3.0, 1.5),
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.55, 0.75, 0.65),
    "payback_period_months": BenchmarkValue("payback_period_months", 6.0, 24.0, 18.0),
}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "commercial district",
    "office",
    "university",
    "residential",
    "transport hub",
    "tourist",
    "mixed",
)


def get_benchmark(metric: str) -> Optional[BenchmarkValue]:
    """Return the benchmark for a metric or None if none is defined."""
    return BENCHMARKS.get(metric)


def check_benchmark(metric: str, value: float) -> Optional[str]:
    """Compare a value with its industry range and return a message if outside."""
    benchmark = BENCHMARKS.get(metric)
    if benchmark is None:
        return None
    if value < benchmark.min_value:
        return (
            f"{metric} = {value:g} is below the typical range "
            f"[{benchmark.min_value:g}, {benchmark.max_value:g}] "
            f"(industry standard {benchmark.industry_standard:g})."
        )
    if value > benchmark.max_value:
        return (
            f"{metric} = {value:g} is above the typical range "
            f"[{benchmark.min_value:g}, {benchmark.max_value:g}] "
            f"(industry standard {benchmark.industry_standard:g})."
        )
    return None


def _check_range(errors: List[str], label: str, value: float, low: float, high: float) -> None:
    if not (low <= value <= high):
        errors.append(f"{label} must be between {low:g} and {high:g} (got {value:g}).")


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Store name must not be empty.")

    # Geographic range checks
    _check_range(errors, "Latitude", project.latitude, -90.0, 90.0)
    _check_range(errors, "Longitude", project.longitude, -180.0, 180.0)

    # Operating range checks
    if project.avg_item_price <= 0:
        errors.append("Average item price must be greater than 0.")
    if project.daily_customers < 0:
        errors.append("Daily customer flow must not be negative.")
    _check_range(errors, "Conversion rate", project.conversion_rate, 0.0, 1.0)
    _check_range(errors, "Ingredient cost ratio", project.ingredient_cost_ratio, 0.0, 1.0)
    _check_range(errors, "Packaging cost ratio", project.packaging_cost_ratio, 0.0, 1.0)
    _check_range(errors, "Commission rate", project.commission_rate, 0.0, 1.0)
    _check_range(errors, "Platform fee rate", project.platform_fee_rate, 0.0, 1.0)
    for label, value in (
        ("Monthly rent", project.monthly_rent),
        ("Monthly labor cost", project.monthly_labor_cost),
        ("Monthly marketing cost", project.monthly_marketing_cost),
        ("Initial investment", project.initial_investment),
    ):
        if value < 0:
            errors.append(f"{label} must not be negative.")

    _check_range(errors, "Platform subsidy rate", project.subsidy_rate, 0.0, 1.0)
    _check_range(errors, "Price elasticity coefficient", project.price_elasticity_coefficient, 0.0, 5.0)
    _check_range(errors, "Category influence factor", project.category_influence_factor, 0.0, 3.0)

    # Category composition checks
    if project.categories:
        if any(v < 0 for v in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.3f}, expected 1.000 "
                f"(they will be normalised in calculations)."
            )
    else:
        warnings.append("No category composition provided.")

    # Logical consistency checks
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios add up to 100% or more of revenue; "
            "the store can never break even."
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of revenue; "
            f"profit margins will be very thin."
        )
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customer flow is 0.")
    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Unrecognised business district type '{project.business_circle_type}'; "
            f"a neutral location factor (1.0) will be used."
        )

    # Benchmark checks
    for metric, value in (
        ("conversion_rate", project.conversion_rate),
        ("ingredient_cost_ratio", project.ingredient_cost_ratio),
        ("packaging_cost_ratio", project.packaging_cost_ratio),
        ("commission_rate", project.commission_rate),
        ("platform_fee_rate", project.platform_fee_rate),
        ("subsidy_rate", project.subsidy_rate),
        ("price_elasticity_coefficient", project.price_elasticity_coefficient),
    ):
        message = check_benchmark(metric, value)
        if message:
            warnings.append(message)

    return errors, warnings
