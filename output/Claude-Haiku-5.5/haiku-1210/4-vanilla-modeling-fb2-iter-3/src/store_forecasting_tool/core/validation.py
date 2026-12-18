"""Parameter validation rules, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry reference value for a critical metric."""

    metric_name: str
    reference_value: float
    unit: str


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range for a project parameter, optionally tied to a benchmark."""

    parameter_name: str
    min_value: float
    max_value: float
    benchmark: Optional[BenchmarkValue] = None


BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.30, "share of unit price"),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.04, "share of unit price"),
    "commission_rate": BenchmarkValue("commission_rate", 0.18, "share of order value"),
    "platform_fee_rate": BenchmarkValue("platform_fee_rate", 0.06, "share of order value"),
    "conversion_rate": BenchmarkValue("conversion_rate", 0.25, "share of exposed customers"),
    "labor_cost_ratio": BenchmarkValue("labor_cost_ratio", 0.22, "share of monthly revenue"),
    "rent_cost_ratio": BenchmarkValue("rent_cost_ratio", 0.10, "share of monthly revenue"),
    "marketing_cost_ratio": BenchmarkValue("marketing_cost_ratio", 0.05, "share of monthly revenue"),
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 65.0, "percent"),
    "payback_period": BenchmarkValue("payback_period", 24.0, "months"),
}

RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 0.0, 20000.0),
    ValidationRule("conversion_rate", 0.0, 1.0, BENCHMARKS["conversion_rate"]),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, BENCHMARKS["ingredient_cost_ratio"]),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, BENCHMARKS["packaging_cost_ratio"]),
    ValidationRule("monthly_rent", 0.0, 10_000_000.0),
    ValidationRule("monthly_labor_cost", 0.0, 10_000_000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 10_000_000.0),
    ValidationRule("commission_rate", 0.0, 0.5, BENCHMARKS["commission_rate"]),
    ValidationRule("platform_fee_rate", 0.0, 0.5, BENCHMARKS["platform_fee_rate"]),
    ValidationRule("initial_investment", 0.0, 1_000_000_000.0),
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
)

RULE_INDEX: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in RULES}

KNOWN_BUSINESS_CIRCLE_TYPES: Tuple[str, ...] = (
    "commercial",
    "office",
    "residential",
    "campus",
    "tourist",
    "transit",
    "mixed",
)

# Metrics where a larger value is worse (checked against benchmark * 1.5).
_HIGHER_IS_WORSE = {"ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"}


def _as_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(number) or math.isinf(number):
        return default
    return number


def check_range(parameter_name: str, value: Any) -> Optional[str]:
    """Return an error message if ``value`` is outside the rule range, otherwise None."""
    rule = RULE_INDEX.get(parameter_name)
    if rule is None:
        return None
    number = _as_float(value)
    if number is None:
        return f"{parameter_name} must be a finite number."
    if number < rule.min_value or number > rule.max_value:
        return (
            f"{parameter_name} must be between {rule.min_value:g} and "
            f"{rule.max_value:g} (got {number:g})."
        )
    return None


def validate_project(project: Any) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns ``(errors, warnings)``."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(getattr(project, "name", "")).strip():
        errors.append("Store name must not be empty.")

    for rule in RULES:
        message = check_range(rule.parameter_name, getattr(project, rule.parameter_name, None))
        if message:
            errors.append(message)

    categories = dict(getattr(project, "categories", {}) or {})
    if not categories:
        errors.append("At least one category proportion is required.")
    else:
        numbers = [_as_float(v, 0.0) for v in categories.values()]
        if any(n < 0 for n in numbers):
            errors.append("Category proportions must not be negative.")
        total = sum(n for n in numbers if n > 0)
        if total <= 0:
            errors.append("Category proportions must sum to a positive value.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalized to 1."
            )

    variable_ratio = sum(
        _as_float(getattr(project, name, 0.0), 0.0) or 0.0
        for name in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate")
    )
    if variable_ratio >= 1.0:
        errors.append(
            "Variable cost ratios (ingredients, packaging, commission, platform fee) "
            "must total less than 100% of unit price."
        )
    elif variable_ratio > 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of unit price; "
            "contribution margin is very thin."
        )

    for rule in RULES:
        if rule.benchmark is None:
            continue
        value = _as_float(getattr(project, rule.parameter_name, None))
        if value is None:
            continue
        reference = rule.benchmark.reference_value
        if rule.parameter_name in _HIGHER_IS_WORSE and value > reference * 1.5:
            warnings.append(
                f"{rule.parameter_name} = {value:.3f} is well above the industry benchmark "
                f"of {reference:.3f} ({rule.benchmark.unit})."
            )
        elif rule.parameter_name == "conversion_rate" and value < reference * 0.5:
            warnings.append(
                f"conversion_rate = {value:.3f} is well below the industry benchmark "
                f"of {reference:.3f} ({rule.benchmark.unit})."
            )

    circle = str(getattr(project, "business_circle_type", "")).strip().lower()
    if circle not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{circle}' is not a known type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)}); default factors will be used."
        )

    if not str(getattr(project, "city", "")).strip():
        warnings.append("City is empty.")

    return errors, warnings
