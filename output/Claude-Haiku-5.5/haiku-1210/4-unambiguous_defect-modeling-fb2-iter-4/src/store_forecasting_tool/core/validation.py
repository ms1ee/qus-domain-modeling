"""Input validation: range checks, logical consistency and benchmark comparison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for one project metric."""

    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: Optional[float] = None


# Industry-standard benchmark values for critical metrics.
BENCHMARKS: Dict[str, float] = {
    "conversion_rate": 0.25,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.04,
    "commission_rate": 0.18,
    "platform_fee_rate": 0.006,
    "gross_profit_margin": 55.0,   # percent of revenue
    "payback_months": 24.0,
    "labor_ratio": 0.25,           # labor cost / revenue
    "rent_ratio": 0.10,            # rent / revenue
    "marketing_ratio": 0.05,       # marketing / revenue
}

VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("avg_item_price", 1.0, 500.0),
    ValidationRule("daily_customers", 1.0, 50000.0),
    ValidationRule("conversion_rate", 0.01, 0.9, BENCHMARKS["conversion_rate"]),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.8, BENCHMARKS["ingredient_cost_ratio"]),
    ValidationRule("packaging_cost_ratio", 0.0, 0.2, BENCHMARKS["packaging_cost_ratio"]),
    ValidationRule("monthly_rent", 0.0, 1000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.4, BENCHMARKS["commission_rate"]),
    ValidationRule("platform_fee_rate", 0.0, 0.1, BENCHMARKS["platform_fee_rate"]),
    ValidationRule("initial_investment", 0.0, 100000000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, 0.05),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, 1.5),
    ValidationRule("category_influence_factor", 0.5, 1.5, 1.0),
)

CATEGORY_SUM_TOLERANCE = 0.01


def _check_categories(project) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    if not project.categories:
        errors.append("At least one category proportion is required.")
        return errors, warnings
    for name, ratio in project.categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"Category '{name}' proportion {ratio:g} must be between 0 and 1.")
    total = sum(project.categories.values())
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        warnings.append(f"Category proportions sum to {total:.1%}, expected 100%.")
    for name in project.category_influence_factors:
        if name not in project.categories:
            warnings.append(f"Influence factor given for unknown category '{name}'.")
    return errors, warnings


def _check_consistency(project) -> List[str]:
    warnings: List[str] = []
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%} of revenue, leaving less than 10% margin."
        )
    thresholds = [t for t, _ in project.cost_tiers]
    if thresholds != sorted(thresholds):
        warnings.append("Cost tier thresholds should be listed in ascending order.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append("A platform subsidy above 20% will significantly erode merchant margins.")
    if project.conversion_rate > 0.8:
        warnings.append("In-store conversion rate above 80% is unusually high; please verify.")
    return warnings


def benchmark_warnings(project) -> List[str]:
    """Compare critical metrics with industry benchmarks."""
    warnings: List[str] = []
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"]:
        warnings.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} is above the "
            f"{BENCHMARKS['ingredient_cost_ratio']:.0%} benchmark."
        )
    if project.packaging_cost_ratio > BENCHMARKS["packaging_cost_ratio"]:
        warnings.append(
            f"Packaging cost ratio {project.packaging_cost_ratio:.1%} is above the "
            f"{BENCHMARKS['packaging_cost_ratio']:.0%} benchmark."
        )
    if project.commission_rate > BENCHMARKS["commission_rate"]:
        warnings.append(
            f"Commission rate {project.commission_rate:.1%} is above the "
            f"{BENCHMARKS['commission_rate']:.0%} benchmark."
        )
    if project.platform_fee_rate > BENCHMARKS["platform_fee_rate"]:
        warnings.append(
            f"Platform fee rate {project.platform_fee_rate:.2%} is above the "
            f"{BENCHMARKS['platform_fee_rate']:.1%} benchmark."
        )
    if project.conversion_rate < BENCHMARKS["conversion_rate"]:
        warnings.append(
            f"In-store conversion rate {project.conversion_rate:.1%} is below the "
            f"{BENCHMARKS['conversion_rate']:.0%} benchmark."
        )
    return warnings


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns:
        (errors, warnings): errors violate range checks; warnings are consistency
        prompts and benchmark comparisons.
    """
    errors: List[str] = []
    warnings: List[str] = []
    if not str(project.name).strip():
        errors.append("Project name must not be empty.")
    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.metric_name))
        if not (rule.min_value <= value <= rule.max_value):
            errors.append(
                f"{rule.metric_name} = {value:g} is outside the allowed range "
                f"[{rule.min_value:g}, {rule.max_value:g}]."
            )
    cat_errors, cat_warnings = _check_categories(project)
    errors.extend(cat_errors)
    warnings.extend(cat_warnings)
    warnings.extend(_check_consistency(project))
    warnings.extend(benchmark_warnings(project))
    return errors, warnings
