"""Input validation: range checks, logical consistency and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

BENCHMARK_WARNING_RATIO = 0.8
BENCHMARK_EXEMPT = frozenset({"longitude", "latitude"})


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for one metric."""

    metric_name: str
    min_value: float
    max_value: float
    benchmark_value: float


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("avg_item_price", 1.0, 1000.0, 35.0),
    ValidationRule("daily_customers", 1.0, 10000.0, 300.0),
    ValidationRule("conversion_rate", 0.01, 1.0, 0.30),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.80, 0.30),
    ValidationRule("packaging_cost_ratio", 0.0, 0.30, 0.04),
    ValidationRule("monthly_rent", 0.0, 500000.0, 20000.0),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0, 60000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, 5000.0),
    ValidationRule("commission_rate", 0.0, 0.50, 0.02),
    ValidationRule("platform_fee_rate", 0.0, 0.50, 0.06),
    ValidationRule("initial_investment", 0.0, 100000000.0, 800000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.50, 0.05),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, 1.5),
    ValidationRule("category_influence_factor", 0.1, 3.0, 1.0),
    ValidationRule("longitude", -180.0, 180.0, 0.0),
    ValidationRule("latitude", -90.0, 90.0, 0.0),
)

RULES_BY_NAME: dict[str, ValidationRule] = {rule.metric_name: rule for rule in VALIDATION_RULES}


def get_rule(metric_name: str) -> Optional[ValidationRule]:
    """Return the validation rule for a metric, or None if there is none."""
    return RULES_BY_NAME.get(metric_name)


def check_range(metric_name: str, value: Any) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    rule = RULES_BY_NAME.get(metric_name)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{metric_name} must be a number (got {value!r})."
    if math.isnan(number) or number < rule.min_value or number > rule.max_value:
        return (
            f"{metric_name} must be between {rule.min_value:g} and {rule.max_value:g} "
            f"(got {value})."
        )
    return None


def benchmark_deviation(metric_name: str, value: Any) -> Optional[float]:
    """Relative deviation of ``value`` from the industry benchmark (e.g. 0.25 = +25%)."""
    rule = RULES_BY_NAME.get(metric_name)
    if rule is None or rule.benchmark_value == 0:
        return None
    return (float(value) - rule.benchmark_value) / abs(rule.benchmark_value)


def validate_project(project: Any) -> dict[str, list[str]]:
    """Run range checks, logical consistency checks and benchmark comparisons.

    Returns a dictionary with ``"errors"`` (blocking problems) and
    ``"warnings"`` (logical or benchmark prompts).
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.metric_name, None)
        if value is None:
            errors.append(f"{rule.metric_name} is missing.")
            continue
        message = check_range(rule.metric_name, value)
        if message:
            errors.append(message)
            continue
        if rule.metric_name in BENCHMARK_EXEMPT:
            continue
        deviation = benchmark_deviation(rule.metric_name, value)
        if deviation is not None and abs(deviation) > BENCHMARK_WARNING_RATIO:
            warnings.append(
                f"{rule.metric_name} = {value} deviates {deviation * 100:+.0f}% "
                f"from the industry benchmark {rule.benchmark_value:g}."
            )

    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        if any(float(v) < 0 for v in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f} instead of 1.00; "
                "they will be normalised in calculations."
            )

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredients, packaging, commission, platform fee) "
            "add up to 100% or more; the store cannot earn a margin."
        )
    elif variable_ratio > 0.6:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio * 100:.1f}% of sales, "
            "which leaves little room for fixed costs."
        )

    fixed_monthly = (
        float(project.monthly_rent)
        + float(project.monthly_labor_cost)
        + float(project.monthly_marketing_cost)
    )
    potential_revenue = (
        float(project.daily_customers) * float(project.avg_item_price) * 30.0
    )
    if potential_revenue > 0 and fixed_monthly > 0.8 * potential_revenue:
        warnings.append(
            "Fixed monthly costs exceed 80% of the maximum potential revenue "
            "(daily customers x item price x 30)."
        )

    if float(project.longitude) == 0.0 and float(project.latitude) == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the store location.")

    return {"errors": errors, "warnings": warnings}
