"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:  # pragma: no cover
    from .project_models import Project


@dataclass
class ValidationRule:
    metric_name: str
    min_value: float
    max_value: float


@dataclass
class IndustryBenchmark:
    metric_name: str
    benchmark_value: float


VALIDATION_RULES: dict[str, ValidationRule] = {
    r.metric_name: r
    for r in [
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
        ValidationRule("platform_fee_rate", 0.0, 0.5),
        ValidationRule("initial_investment", 0.0, 10000000.0),
    ]
}

INDUSTRY_BENCHMARKS: dict[str, IndustryBenchmark] = {
    b.metric_name: b
    for b in [
        IndustryBenchmark("ingredient_cost_ratio", 0.32),
        IndustryBenchmark("packaging_cost_ratio", 0.04),
        IndustryBenchmark("commission_rate", 0.06),
        IndustryBenchmark("platform_fee_rate", 0.06),
        IndustryBenchmark("conversion_rate", 0.35),
        IndustryBenchmark("labor_cost_ratio", 0.25),
        IndustryBenchmark("rent_cost_ratio", 0.10),
        IndustryBenchmark("gross_profit_margin", 0.60),
    ]
}

BENCHMARK_DEVIATION_TOLERANCE = 0.30


def validate_value(metric: str, value: Any) -> Optional[str]:
    """Range-check one parameter. Returns an error message or None."""
    rule = VALIDATION_RULES.get(metric)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{metric} must be a number"
    if math.isnan(number) or math.isinf(number):
        return f"{metric} must be a finite number"
    if number < rule.min_value or number > rule.max_value:
        return (f"{metric} must be between {rule.min_value:g} and "
                f"{rule.max_value:g} (got {number:g})")
    return None


def _benchmark_note(metric: str, value: float, higher_is_worse: bool = True) -> Optional[str]:
    bench = INDUSTRY_BENCHMARKS.get(metric)
    if bench is None or bench.benchmark_value == 0:
        return None
    deviation = (value - bench.benchmark_value) / bench.benchmark_value
    if abs(deviation) <= BENCHMARK_DEVIATION_TOLERANCE:
        return None
    direction = "above" if deviation > 0 else "below"
    return (f"{metric} = {value:.2%} is {direction} the industry benchmark "
            f"of {bench.benchmark_value:.2%}")


def validate_project(project: "Project") -> dict[str, list[str]]:
    """Run range checks, logical consistency checks and benchmark comparisons.

    Returns a dict with keys ``errors``, ``warnings`` and ``benchmark_notes``.
    """
    errors: list[str] = []
    warnings: list[str] = []
    notes: list[str] = []

    if not str(project.name).strip():
        errors.append("project name must not be empty")
    if not str(project.city).strip():
        errors.append("city must not be empty")

    for metric in VALIDATION_RULES:
        message = validate_value(metric, getattr(project, metric))
        if message:
            errors.append(message)

    categories = project.categories or {}
    if not categories:
        errors.append("at least one category proportion is required")
    else:
        for name, ratio in categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"category '{name}' proportion must be between 0 and 1")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"category proportions must sum to 1 (current sum {total:.3f})")

    cost_ratio_sum = (project.ingredient_cost_ratio + project.packaging_cost_ratio
                      + project.commission_rate + project.platform_fee_rate)
    if cost_ratio_sum >= 0.9:
        errors.append(f"variable cost ratios sum to {cost_ratio_sum:.2f}; "
                      "the store cannot be profitable")
    elif cost_ratio_sum > 0.7:
        warnings.append(f"variable cost ratios sum to {cost_ratio_sum:.2f}; "
                        "margins will be very thin")

    if project.longitude == 0 and project.latitude == 0:
        warnings.append("coordinates are both zero; please check the location")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be zero")
    if project.daily_customers > 0 and project.conversion_rate == 0:
        warnings.append("order conversion rate is zero; no orders will be forecast")

    for metric, value, higher_is_worse in [
        ("ingredient_cost_ratio", project.ingredient_cost_ratio, True),
        ("packaging_cost_ratio", project.packaging_cost_ratio, True),
        ("commission_rate", project.commission_rate, True),
        ("platform_fee_rate", project.platform_fee_rate, True),
        ("conversion_rate", project.conversion_rate, False),
    ]:
        note = _benchmark_note(metric, value, higher_is_worse)
        if note:
            notes.append(note)

    return {"errors": errors, "warnings": warnings, "benchmark_notes": notes}
