"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and industry benchmark for one parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    benchmark_value: float
    description: str = ""


VALIDATION_RULES: Dict[str, ValidationRule] = {
    rule.parameter_name: rule
    for rule in (
        ValidationRule("longitude", -180.0, 180.0, 0.0, "Longitude (decimal degrees)"),
        ValidationRule("latitude", -90.0, 90.0, 0.0, "Latitude (decimal degrees)"),
        ValidationRule("avg_item_price", 5.0, 500.0, 35.0, "Average item price (CNY)"),
        ValidationRule("daily_customers", 10.0, 5000.0, 400.0, "Daily customer exposure"),
        ValidationRule("conversion_rate", 0.01, 0.80, 0.15, "In-store conversion rate"),
        ValidationRule("ingredient_cost_ratio", 0.10, 0.60, 0.30, "Ingredient cost ratio"),
        ValidationRule("packaging_cost_ratio", 0.00, 0.20, 0.05, "Packaging cost ratio"),
        ValidationRule("monthly_rent", 0.0, 500000.0, 30000.0, "Monthly rent (CNY)"),
        ValidationRule("monthly_labor_cost", 0.0, 500000.0, 40000.0, "Monthly labor cost (CNY)"),
        ValidationRule("monthly_marketing_cost", 0.0, 200000.0, 5000.0, "Monthly marketing (CNY)"),
        ValidationRule("commission_rate", 0.0, 0.30, 0.15, "Commission rate"),
        ValidationRule("platform_fee_rate", 0.0, 0.10, 0.03, "Platform fee rate"),
        ValidationRule("initial_investment", 0.0, 10_000_000.0, 600_000.0, "Initial investment (CNY)"),
        ValidationRule("subsidy_rate", 0.0, 0.50, 0.05, "Platform subsidy rate"),
        ValidationRule("price_elasticity", 0.1, 5.0, 1.5, "Price elasticity coefficient"),
        ValidationRule("category_influence_factor", 0.5, 2.0, 1.0, "Category influence factor"),
    )
}

NO_BENCHMARK_FIELDS = ("longitude", "latitude")


def check_parameter(name: str, value: object) -> Optional[str]:
    """Return an error message when ``value`` is outside the allowed range."""
    rule = VALIDATION_RULES.get(name)
    if rule is None:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{name} must be a number"
    if math.isnan(number) or math.isinf(number):
        return f"{name} must be a finite number"
    if number < rule.min_value or number > rule.max_value:
        return (
            f"{name} = {number:g} is outside the allowed range "
            f"[{rule.min_value:g}, {rule.max_value:g}]"
        )
    return None


def benchmark_note(name: str, value: float) -> Optional[str]:
    """Return a note when a value deviates strongly from its industry benchmark."""
    if name in NO_BENCHMARK_FIELDS:
        return None
    rule = VALIDATION_RULES.get(name)
    if rule is None or rule.benchmark_value == 0:
        return None
    ratio = value / rule.benchmark_value
    if ratio > 1.5:
        return (
            f"{rule.description or name} = {value:g} is well above the industry "
            f"benchmark of {rule.benchmark_value:g}"
        )
    if ratio < 0.5:
        return (
            f"{rule.description or name} = {value:g} is well below the industry "
            f"benchmark of {rule.benchmark_value:g}"
        )
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns ``(errors, warnings)``."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("Project name must not be empty")

    for name in VALIDATION_RULES:
        value = getattr(project, name)
        error = check_parameter(name, value)
        if error:
            errors.append(error)
        else:
            note = benchmark_note(name, value)
            if note:
                warnings.append(note)

    if not project.categories:
        errors.append("At least one category is required")
    else:
        for cat_name, ratio in project.categories.items():
            if not 0.0 <= ratio <= 1.0:
                errors.append(f"Category '{cat_name}' proportion must be between 0 and 1")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 1 (current sum {total:.3f})")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios add up to 100% or more; the store cannot be profitable"
        )
    elif variable_ratio > 0.6:
        warnings.append(
            f"Variable cost ratios add up to {variable_ratio:.0%}, which leaves a thin margin"
        )

    if project.conversion_rate > 0.5:
        warnings.append("In-store conversion rate above 50% is unusually high")
    if project.monthly_labor_cost == 0:
        warnings.append("Monthly labor cost is zero; please confirm this input")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero")

    return errors, warnings
