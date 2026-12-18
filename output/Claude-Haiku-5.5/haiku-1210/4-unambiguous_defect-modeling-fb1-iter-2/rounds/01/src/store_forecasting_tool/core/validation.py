"""Input validation, logical consistency checks and industry benchmark values."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .project_models import Project

INVALID_NAME_CHARACTERS: str = '\\/:*?"<>|'


@dataclass(frozen=True)
class ValidationRule:
    """Range check for a single numeric project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a key operating metric."""

    metric_name: str
    benchmark_value: float
    unit: str
    higher_is_better: bool = False


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price must be between 1 and 1000 yuan."),
    ValidationRule("daily_customers", 1.0, 100000.0, "Daily customers must be between 1 and 100000."),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be between 0 and 1."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9, "Ingredient cost ratio must be between 0 and 0.9."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0 and 0.3."),
    ValidationRule("commission_rate", 0.0, 0.3, "Commission rate must be between 0 and 0.3."),
    ValidationRule("platform_fee_rate", 0.0, 0.3, "Platform fee rate must be between 0 and 0.3."),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "Monthly rent must be between 0 and 1000000 yuan."),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0, "Monthly labor cost must be between 0 and 2000000 yuan."),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "Monthly marketing cost must be between 0 and 1000000 yuan."),
    ValidationRule("initial_investment", 0.0, 50000000.0, "Initial investment must be between 0 and 50000000 yuan."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be between 0 and 0.5."),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, "Price elasticity coefficient must be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.1, 3.0, "Category influence factor must be between 0.1 and 3."),
)

RULES_BY_FIELD: dict[str, ValidationRule] = {rule.field_name: rule for rule in VALIDATION_RULES}

BENCHMARKS: dict[str, BenchmarkValue] = {
    benchmark.metric_name: benchmark
    for benchmark in (
        BenchmarkValue("gross_profit_margin", 0.55, "ratio", True),
        BenchmarkValue("net_profit_margin", 0.10, "ratio", True),
        BenchmarkValue("ingredient_cost_ratio", 0.30, "ratio", False),
        BenchmarkValue("labor_cost_ratio", 0.25, "ratio", False),
        BenchmarkValue("rent_cost_ratio", 0.10, "ratio", False),
        BenchmarkValue("marketing_cost_ratio", 0.05, "ratio", False),
        BenchmarkValue("channel_fee_ratio", 0.15, "ratio", False),
        BenchmarkValue("conversion_rate", 0.25, "ratio", True),
        BenchmarkValue("payback_period_months", 18.0, "months", False),
    )
}


def get_benchmark(metric_name: str) -> BenchmarkValue:
    """Return the industry benchmark for a metric."""
    return BENCHMARKS[metric_name]


def check_value(field_name: str, value: object) -> Optional[str]:
    """Return an error message if ``value`` violates the rule for ``field_name``."""
    rule = RULES_BY_FIELD.get(field_name)
    if rule is None:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{rule.message} (value is not a number: {value!r})"
    if not math.isfinite(number) or not (rule.min_value <= number <= rule.max_value):
        return f"{rule.message} (current value: {value})"
    return None


def validate_project(project: Project) -> list[str]:
    """Return blocking validation errors for a project (empty list means valid)."""
    errors: list[str] = []
    if not project.name:
        errors.append("Project name must not be empty.")
    elif any(char in INVALID_NAME_CHARACTERS for char in project.name):
        errors.append(f"Project name must not contain any of: {INVALID_NAME_CHARACTERS}")
    for rule in VALIDATION_RULES:
        message = check_value(rule.field_name, getattr(project, rule.field_name, None))
        if message:
            errors.append(message)
    if any(value < 0 for value in project.categories.values()):
        errors.append("Category proportions must not be negative.")
    return errors


def consistency_warnings(project: Project) -> list[str]:
    """Return logical-consistency prompts that do not block the analysis."""
    warnings: list[str] = []
    if not project.categories:
        warnings.append("No category composition provided; category match uses the base level.")
    else:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalised to 100%."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving very little margin."
        )
    if project.conversion_rate > 0.5:
        warnings.append("In-store conversion rate above 50% is unusually high for chain restaurants.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high and may not be sustainable.")
    if project.initial_investment <= 0:
        warnings.append("Initial investment is zero; the payback period will be reported as 0.")
    return warnings
