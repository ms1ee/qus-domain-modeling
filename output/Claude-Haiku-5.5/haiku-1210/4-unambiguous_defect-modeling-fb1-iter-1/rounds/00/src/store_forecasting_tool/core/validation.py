"""Parameter range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .project_models import (
    BUSINESS_CIRCLE_LOCATION_FACTORS,
    NUMERIC_FIELDS,
    Project,
)


@dataclass(frozen=True)
class ValidationRule:
    """Admissible range and industry benchmark for one parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    benchmark_value: float


def _rule(name: str, lo: float, hi: float, bench: float) -> ValidationRule:
    return ValidationRule(name, lo, hi, bench)


VALIDATION_RULES: Dict[str, ValidationRule] = {
    r.parameter_name: r
    for r in (
        _rule("avg_item_price", 5.0, 500.0, 35.0),
        _rule("daily_customers", 50.0, 5000.0, 800.0),
        _rule("conversion_rate", 0.01, 1.0, 0.25),
        _rule("ingredient_cost_ratio", 0.05, 0.6, 0.32),
        _rule("packaging_cost_ratio", 0.0, 0.15, 0.05),
        _rule("monthly_rent", 0.0, 300000.0, 30000.0),
        _rule("monthly_labor_cost", 0.0, 400000.0, 60000.0),
        _rule("monthly_marketing_cost", 0.0, 200000.0, 8000.0),
        _rule("commission_rate", 0.0, 0.3, 0.05),
        _rule("platform_fee_rate", 0.0, 0.3, 0.06),
        _rule("initial_investment", 0.0, 10000000.0, 800000.0),
        _rule("longitude", 73.0, 135.0, 116.0),
        _rule("latitude", 18.0, 54.0, 31.0),
        _rule("platform_subsidy_rate", 0.0, 0.5, 0.05),
        _rule("price_elasticity_coefficient", 0.0, 5.0, 1.5),
        _rule("category_influence_factor", 0.1, 3.0, 1.0),
    )
}

FORECAST_SETTING_FIELDS: Tuple[str, ...] = (
    "platform_subsidy_rate",
    "price_elasticity_coefficient",
    "category_influence_factor",
)
BENCHMARK_EXCLUDED = {"longitude", "latitude"}
BENCHMARK_TOLERANCE = 0.5
CATEGORY_SUM_TOLERANCE = 0.01
VARIABLE_COST_WARNING_LEVEL = 0.9


def check_value_range(parameter: str, value: float) -> Optional[str]:
    """Return an error message when ``value`` is outside the admissible range."""
    rule = VALIDATION_RULES.get(parameter)
    if rule is None:
        return None
    if not math.isfinite(value):
        return f"{parameter} must be a finite number"
    if value < rule.min_value or value > rule.max_value:
        return (
            f"{parameter}={value:g} is outside the admissible range "
            f"[{rule.min_value:g}, {rule.max_value:g}]"
        )
    return None


def _project_value(project: Project, name: str) -> float:
    if name in FORECAST_SETTING_FIELDS:
        return float(project.forecast_settings.get(name, VALIDATION_RULES[name].benchmark_value))
    return float(getattr(project, name))


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Validate a project.

    Returns a dictionary with three lists:
    ``errors`` (hard range violations), ``warnings`` (logical consistency prompts)
    and ``benchmarks`` (values deviating strongly from industry benchmarks).
    """
    errors: List[str] = []
    warnings: List[str] = []
    benchmarks: List[str] = []

    if not project.name:
        errors.append("Store name must not be empty.")

    for field in NUMERIC_FIELDS:
        value = float(getattr(project, field))
        message = check_value_range(field, value)
        if message:
            errors.append(message)

    for field in FORECAST_SETTING_FIELDS:
        value = _project_value(project, field)
        message = check_value_range(field, value)
        if message:
            errors.append(message)

    if not project.categories:
        warnings.append("No category composition provided; category match uses a neutral value.")
    else:
        if any(v < 0 for v in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category proportions sum to {total:.2f}, expected 1.00 "
                "(they are normalised during forecasting)."
            )

    if project.business_circle_type.lower() not in {
        k.lower() for k in BUSINESS_CIRCLE_LOCATION_FACTORS
    }:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type; "
            "a neutral location factor (1.0) will be used."
        )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= VARIABLE_COST_WARNING_LEVEL:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; "
            "contribution margin is nearly zero or negative."
        )

    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero.")

    for name, rule in VALIDATION_RULES.items():
        if name in BENCHMARK_EXCLUDED or rule.benchmark_value == 0:
            continue
        try:
            value = _project_value(project, name)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        deviation = abs(value - rule.benchmark_value) / abs(rule.benchmark_value)
        if deviation > BENCHMARK_TOLERANCE:
            benchmarks.append(
                f"{name}={value:g} deviates {deviation:.0%} from the industry benchmark "
                f"{rule.benchmark_value:g}."
            )

    return {"errors": errors, "warnings": warnings, "benchmarks": benchmarks}
