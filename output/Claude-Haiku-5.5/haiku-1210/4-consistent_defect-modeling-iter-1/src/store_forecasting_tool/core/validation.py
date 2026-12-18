"""Input validation: range checks, logical consistency prompts and benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ValidationRule:
    attribute_name: str
    min_value: float
    max_value: float


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    higher_is_better: bool = False


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 500.0),
    ValidationRule("daily_customers", 0.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 1000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.3),
    ValidationRule("initial_investment", 0.0, 20000000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5),
    ValidationRule("price_elasticity", 0.0, 5.0),
    ValidationRule("category_influence_factor", 0.5, 1.5),
)

BENCHMARKS: Tuple[BenchmarkValue, ...] = (
    BenchmarkValue("conversion_rate", 0.35, higher_is_better=True),
    BenchmarkValue("ingredient_cost_ratio", 0.30),
    BenchmarkValue("packaging_cost_ratio", 0.05),
    BenchmarkValue("commission_rate", 0.18),
    BenchmarkValue("gross_profit_margin", 0.60, higher_is_better=True),
    BenchmarkValue("payback_period_months", 24.0),
    BenchmarkValue("rent_to_revenue_ratio", 0.10),
    BenchmarkValue("labor_to_revenue_ratio", 0.25),
)

_RULES_BY_NAME: Dict[str, ValidationRule] = {rule.attribute_name: rule for rule in VALIDATION_RULES}
_BENCHMARKS_BY_NAME: Dict[str, BenchmarkValue] = {b.metric_name: b for b in BENCHMARKS}


def get_benchmark(metric_name: str) -> Optional[BenchmarkValue]:
    """Return the industry benchmark for a metric, if defined."""
    return _BENCHMARKS_BY_NAME.get(metric_name)


def check_value(attribute_name: str, value: Any) -> List[str]:
    """Range-check a single attribute value and return a list of problem messages."""
    rule = _RULES_BY_NAME.get(attribute_name)
    if rule is None:
        return []
    try:
        number = float(value)
    except (TypeError, ValueError):
        return [f"{attribute_name} must be a number."]
    if not math.isfinite(number):
        return [f"{attribute_name} must be a finite number."]
    if number < rule.min_value or number > rule.max_value:
        return [f"{attribute_name} must be between {rule.min_value:g} and "
                f"{rule.max_value:g} (got {number:g})."]
    return []


def _num(project: Any, attribute: str) -> float:
    value = getattr(project, attribute, None)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def validate_project(project: Any) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not str(getattr(project, "name", "")).strip():
        errors.append("Store name must not be empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.attribute_name, None)
        if value is None:
            errors.append(f"{rule.attribute_name} is missing.")
            continue
        errors.extend(check_value(rule.attribute_name, value))

    categories = dict(getattr(project, "categories", {}) or {})
    if not categories:
        errors.append("At least one product category is required.")
    else:
        if any(_safe_float(v) < 0 for v in categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(_safe_float(v) for v in categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions must sum to 1.00 (current sum {total:.2f}).")

    variable_ratio = (_num(project, "ingredient_cost_ratio")
                      + _num(project, "packaging_cost_ratio")
                      + _num(project, "commission_rate")
                      + _num(project, "platform_fee_rate"))
    if variable_ratio >= 1.0:
        errors.append(f"Variable cost ratios add up to {variable_ratio:.0%}, which leaves no "
                      "margin. Reduce ingredient, packaging, commission or platform fee ratios.")
    elif variable_ratio > 0.70:
        warnings.append(f"Variable cost ratios add up to {variable_ratio:.0%}; the store has a "
                        "very thin contribution margin.")

    for metric in ("conversion_rate", "ingredient_cost_ratio",
                   "packaging_cost_ratio", "commission_rate"):
        benchmark = get_benchmark(metric)
        if benchmark is None:
            continue
        value = _num(project, metric)
        if benchmark.higher_is_better and value < benchmark.value:
            warnings.append(f"{metric} is {value:.2%}, below the industry benchmark of "
                            f"{benchmark.value:.0%}.")
        elif not benchmark.higher_is_better and value > benchmark.value:
            warnings.append(f"{metric} is {value:.2%}, above the industry benchmark of "
                            f"{benchmark.value:.0%}.")

    if _num(project, "initial_investment") <= 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")
    if _num(project, "daily_customers") <= 0:
        warnings.append("Daily passing customers is zero; no orders can be forecast.")

    return errors, warnings


def _safe_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0
