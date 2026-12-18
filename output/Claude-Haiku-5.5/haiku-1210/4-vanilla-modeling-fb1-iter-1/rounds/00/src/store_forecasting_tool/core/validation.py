"""Range checks, logical consistency checks and industry benchmark comparisons."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Optional

from ..config import BENCHMARKS, HIGHER_IS_BETTER


@dataclass(frozen=True)
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    benchmark_value: float


_RULE_LIST = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90"),
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price should be between 1 and 1000"),
    ValidationRule("daily_customers", 0.0, 100000.0, "Daily customers should be between 0 and 100000"),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.8, "Ingredient cost ratio must be between 0 and 0.8"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0 and 0.3"),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "Monthly rent must be between 0 and 10,000,000"),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "Monthly labour cost must be between 0 and 10,000,000"),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "Monthly marketing cost must be between 0 and 10,000,000"),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be between 0 and 0.5"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be between 0 and 0.5"),
    ValidationRule("initial_investment", 0.0, 1000000000.0, "Initial investment must be between 0 and 1,000,000,000"),
    ValidationRule("subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be between 0 and 0.5"),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity coefficient must be between 0 and 5"),
    ValidationRule("category_influence_factor", 0.1, 3.0, "Category influence factor must be between 0.1 and 3"),
]

VALIDATION_RULES: dict[str, ValidationRule] = {rule.parameter_name: rule for rule in _RULE_LIST}

BENCHMARK_TABLE: dict[str, Benchmark] = {
    name: Benchmark(name, value) for name, value in BENCHMARKS.items()
}


def check_value(parameter: str, value: Any) -> Optional[str]:
    """Return an error message if the value violates the range rule, otherwise None."""
    rule = VALIDATION_RULES.get(parameter)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{parameter} must be a number"
    if math.isnan(number):
        return f"{parameter} must be a number"
    if number < rule.min_value or number > rule.max_value:
        return f"{rule.message} (got {number:g})"
    return None


def validate_project(project) -> list[str]:
    """Return a list of validation issues (range errors and logical consistency prompts)."""
    issues: list[str] = []
    if not str(project.name).strip():
        issues.append("Project name must not be empty.")
    if any(ch in str(project.name) for ch in "/\\"):
        issues.append("Project name must not contain slashes.")

    for parameter in VALIDATION_RULES:
        error = check_value(parameter, getattr(project, parameter))
        if error:
            issues.append(error)

    if not project.categories:
        issues.append("At least one category is required.")
    else:
        if any(v < 0 for v in project.categories.values()):
            issues.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            issues.append(f"Category proportions sum to {total:.2f}; they should sum to 1.00.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        issues.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving almost no contribution margin."
        )
    if project.conversion_rate > 0.8:
        issues.append("In-store conversion rate above 80% is unusually high; please verify.")
    if project.subsidy_rate > 0.2:
        issues.append("Platform subsidy above 20% is unusually high; please verify.")
    if project.monthly_rent == 0 and project.initial_investment == 0:
        issues.append("Rent and initial investment are both zero; please verify the inputs.")
    return issues


def compare_with_benchmarks(metrics: dict[str, Any]) -> list[str]:
    """Compare metrics against industry benchmark values and return readable messages."""
    messages: list[str] = []
    for metric, raw_value in metrics.items():
        bench = BENCHMARK_TABLE.get(metric)
        if bench is None or raw_value is None:
            continue
        value = float(raw_value)
        higher = metric in HIGHER_IS_BETTER
        target = bench.benchmark_value
        if higher and value < target:
            messages.append(f"{metric} = {value:.3f} is below the industry benchmark {target:.3f}.")
        elif not higher and value > target:
            messages.append(f"{metric} = {value:.3f} is above the industry benchmark {target:.3f}.")
        else:
            messages.append(f"{metric} = {value:.3f} meets the industry benchmark {target:.3f}.")
    return messages
