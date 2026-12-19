"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range for a project parameter (stored units)."""

    parameter_name: str
    min_value: float
    max_value: float


VALIDATION_RULES = (
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 0.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 1.0),
    ValidationRule("commission_rate", 0.0, 1.0),
    ValidationRule("platform_fee_rate", 0.0, 1.0),
    ValidationRule("monthly_rent", 0.0, 10_000_000.0),
    ValidationRule("monthly_labor_cost", 0.0, 10_000_000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 10_000_000.0),
    ValidationRule("initial_investment", 0.0, 100_000_000.0),
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
)

RULE_BY_NAME: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in VALIDATION_RULES}


@dataclass(frozen=True)
class Benchmark:
    """Industry reference range for a critical metric."""

    metric_name: str
    low: float
    high: float


BENCHMARKS: Dict[str, Benchmark] = {
    "gross_profit_margin": Benchmark("gross_profit_margin", 0.50, 0.70),
    "ingredient_cost_ratio": Benchmark("ingredient_cost_ratio", 0.25, 0.35),
    "labor_cost_ratio": Benchmark("labor_cost_ratio", 0.15, 0.30),
    "rent_cost_ratio": Benchmark("rent_cost_ratio", 0.04, 0.12),
    "conversion_rate": Benchmark("conversion_rate", 0.20, 0.45),
    "payback_period_months": Benchmark("payback_period_months", 0.0, 24.0),
}


def check_ranges(project) -> List[str]:
    """Return a list of range/validity error messages (empty when valid)."""
    errors: List[str] = []
    for rule in VALIDATION_RULES:
        if not hasattr(project, rule.parameter_name):
            continue
        value = float(getattr(project, rule.parameter_name))
        if not math.isfinite(value) or value < rule.min_value or value > rule.max_value:
            errors.append(
                f"{rule.parameter_name} must be within [{rule.min_value:g}, {rule.max_value:g}], got {value:g}"
            )

    categories = getattr(project, "categories", None) or {}
    if not categories:
        errors.append("At least one product category is required.")
    for name, ratio in categories.items():
        if not math.isfinite(ratio) or not 0.0 <= ratio <= 1.0:
            errors.append(f"Category '{name}' proportion must be within [0, 1], got {ratio:g}")

    subsidy = float(getattr(project, "subsidy_rate", 0.0))
    if not 0.0 <= subsidy <= 0.5:
        errors.append(f"subsidy_rate must be within [0, 0.5], got {subsidy:g}")

    elasticity = float(getattr(project, "price_elasticity", 1.5))
    if not 0.0 <= elasticity <= 5.0:
        errors.append(f"price_elasticity must be within [0, 5], got {elasticity:g}")

    return errors


def check_consistency(project) -> List[str]:
    """Return logical consistency warnings (non-fatal)."""
    warnings: List[str] = []
    categories = getattr(project, "categories", None) or {}
    if categories:
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.2f}; they should add up to 1.00.")

    variable_ratio = (
        float(getattr(project, "ingredient_cost_ratio", 0.0))
        + float(getattr(project, "packaging_cost_ratio", 0.0))
        + float(getattr(project, "commission_rate", 0.0))
        + float(getattr(project, "platform_fee_rate", 0.0))
    )
    if variable_ratio >= 1.0:
        warnings.append("Variable cost ratios reach or exceed 100% of item price; no contribution margin is possible.")
    elif variable_ratio > 0.6:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of item price; margins will be very thin."
        )

    if float(getattr(project, "initial_investment", 0.0)) > 0 and float(getattr(project, "monthly_rent", 0.0)) == 0:
        warnings.append("Initial investment is recorded but monthly rent is zero; please confirm.")

    if float(getattr(project, "latitude", 0.0)) == 0.0 and float(getattr(project, "longitude", 0.0)) == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the store location.")

    return warnings


def compare_with_benchmark(metric_name: str, value: float) -> str:
    """Describe how a metric value compares with its industry benchmark range."""
    bench = BENCHMARKS.get(metric_name)
    if bench is None:
        return "no benchmark available"
    if bench.low <= value <= bench.high:
        status = "within"
    else:
        status = "outside"
    return f"{status} benchmark range [{bench.low:g}, {bench.high:g}]"
