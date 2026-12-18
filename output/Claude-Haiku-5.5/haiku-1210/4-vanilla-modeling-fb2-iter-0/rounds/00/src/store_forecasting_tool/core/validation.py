"""Parameter range checks, logical consistency prompts and industry benchmark values."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for a metric."""

    metric: str
    min_value: float
    max_value: float
    benchmark_value: float


VALIDATION_RULES = (
    ValidationRule("longitude", -180.0, 180.0, 0.0),
    ValidationRule("latitude", -90.0, 90.0, 0.0),
    ValidationRule("avg_item_price", 5.0, 300.0, 35.0),
    ValidationRule("daily_customers", 10.0, 10000.0, 400.0),
    ValidationRule("conversion_rate", 0.01, 0.95, 0.30),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.60, 0.30),
    ValidationRule("packaging_cost_ratio", 0.0, 0.20, 0.05),
    ValidationRule("monthly_rent", 0.0, 500000.0, 25000.0),
    ValidationRule("monthly_labor_cost", 0.0, 500000.0, 40000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 200000.0, 8000.0),
    ValidationRule("commission_rate", 0.0, 0.35, 0.18),
    ValidationRule("platform_fee_rate", 0.0, 0.10, 0.006),
    ValidationRule("initial_investment", 0.0, 5000000.0, 800000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.50, 0.05),
    ValidationRule("price_elasticity_coefficient", 0.1, 5.0, 1.5),
    ValidationRule("category_influence_factor", 0.1, 3.0, 1.0),
)

RULES_BY_METRIC: Dict[str, ValidationRule] = {rule.metric: rule for rule in VALIDATION_RULES}
BENCHMARKS: Dict[str, float] = {rule.metric: rule.benchmark_value for rule in VALIDATION_RULES}

KNOWN_BUSINESS_CIRCLE_TYPES = (
    "cbd",
    "office",
    "residential",
    "community",
    "university",
    "transport hub",
    "shopping mall",
    "commercial",
    "scenic area",
    "hospital",
    "other",
)


def check_value(metric: str, value: Any) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range of ``metric``, else None."""
    rule = RULES_BY_METRIC.get(metric)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{metric} must be a number"
    if not math.isfinite(number):
        return f"{metric} must be a finite number"
    if number < rule.min_value or number > rule.max_value:
        return (
            f"{metric}={number:g} is outside the allowed range "
            f"[{rule.min_value:g}, {rule.max_value:g}]"
        )
    return None


def validate_project(project: Any) -> List[str]:
    """Run range checks, logical consistency checks and benchmark comparisons.

    Returns a list of human-readable issues (empty when everything is fine).
    """
    issues: List[str] = []

    for metric in RULES_BY_METRIC:
        message = check_value(metric, getattr(project, metric, None))
        if message:
            issues.append(message)

    categories = getattr(project, "categories", {}) or {}
    if not categories:
        issues.append("At least one category is required")
    else:
        for name, ratio in categories.items():
            if ratio < 0 or ratio > 1:
                issues.append(f"Category '{name}' proportion {ratio:g} must be between 0 and 1")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            issues.append(
                f"Category proportions sum to {total:.2f}; they should sum to 1.00"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        issues.append(
            "Variable cost ratios (ingredients, packaging, commission, platform fee) "
            "add up to 100% or more, so no unit profit is possible"
        )

    if project.business_circle_type.strip().lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        issues.append(
            f"Hint: business district type '{project.business_circle_type}' is not a standard type"
        )

    if project.platform_subsidy_rate > 0 and project.avg_item_price <= 0:
        issues.append("Platform subsidy cannot be applied without a positive average item price")

    for metric in ("avg_item_price", "ingredient_cost_ratio", "commission_rate", "conversion_rate"):
        value = float(getattr(project, metric))
        benchmark = BENCHMARKS[metric]
        if benchmark and abs(value - benchmark) / benchmark > 0.5:
            issues.append(
                f"Hint: {metric}={value:g} differs from the industry benchmark {benchmark:g} "
                f"by more than 50%"
            )

    return issues
