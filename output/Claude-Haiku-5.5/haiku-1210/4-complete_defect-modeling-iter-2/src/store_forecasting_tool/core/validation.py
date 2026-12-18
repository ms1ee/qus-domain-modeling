"""Range checks, logical consistency checks, and benchmark comparisons."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List

from .benchmarks import get_benchmark
from .project_models import Project


@dataclass
class ValidationResult:
    parameter_name: str
    is_valid: bool
    message: str


NUMERIC_LIMITS = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1000000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 100000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1000000000.0),
}

TEXT_FIELDS = ("name", "city", "area", "business_circle_type")
BENCHMARK_FIELDS = (
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "commission_rate",
    "platform_fee_rate",
)
CATEGORY_SUM_TOLERANCE = 0.01


def _check_range(name: str, value: float, low: float, high: float) -> ValidationResult:
    if not math.isfinite(value):
        return ValidationResult(name, False, "must be a finite number")
    if value < low or value > high:
        return ValidationResult(name, False, f"{value} is outside the allowed range [{low}, {high}]")
    return ValidationResult(name, True, "within allowed range")


def validate_project(project: Project) -> List[ValidationResult]:
    """Validate all project parameters and return the list of results."""
    results: List[ValidationResult] = []

    # Text fields
    for field_name in TEXT_FIELDS:
        value = str(getattr(project, field_name, "") or "").strip()
        if value:
            results.append(ValidationResult(field_name, True, "provided"))
        else:
            results.append(ValidationResult(field_name, False, "must not be empty"))

    # Numeric range checks
    numeric_values = {}
    for field_name, (low, high) in NUMERIC_LIMITS.items():
        try:
            value = float(getattr(project, field_name))
        except (TypeError, ValueError):
            results.append(ValidationResult(field_name, False, "must be a number"))
            continue
        numeric_values[field_name] = value
        results.append(_check_range(field_name, value, low, high))

    # Category composition
    categories = project.categories or {}
    if not categories:
        results.append(ValidationResult("categories", False, "at least one category is required"))
    else:
        bad = [k for k, v in categories.items() if not (0.0 <= float(v) <= 1.0)]
        if bad:
            results.append(ValidationResult("categories", False, f"ratios out of [0, 1]: {', '.join(bad)}"))
        else:
            total = sum(float(v) for v in categories.values())
            if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
                results.append(
                    ValidationResult(
                        "categories",
                        False,
                        f"category proportions sum to {total * 100:.1f}%, they must sum to 100%",
                    )
                )
            else:
                results.append(ValidationResult("categories", True, "proportions sum to 100%"))

    # Logical consistency
    if all(k in numeric_values for k in (
        "ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"
    )):
        variable_ratio = (
            numeric_values["ingredient_cost_ratio"]
            + numeric_values["packaging_cost_ratio"]
            + numeric_values["commission_rate"]
            + numeric_values["platform_fee_rate"]
        )
        if variable_ratio >= 1.0:
            results.append(
                ValidationResult(
                    "variable_cost_ratios",
                    False,
                    "ingredient, packaging, commission and platform fee ratios reach 100% of revenue; "
                    "the store cannot be profitable",
                )
            )
        else:
            results.append(
                ValidationResult(
                    "variable_cost_ratios",
                    True,
                    f"variable cost ratios total {variable_ratio * 100:.1f}% of revenue",
                )
            )

    if "daily_customers" in numeric_values and numeric_values["daily_customers"] == 0:
        results.append(ValidationResult("daily_customers", True, "WARNING: zero daily customers, no orders expected"))
    if "initial_investment" in numeric_values and numeric_values["initial_investment"] == 0:
        results.append(ValidationResult("initial_investment", True, "WARNING: zero initial investment"))

    # Benchmark comparisons (warnings only)
    for field_name in BENCHMARK_FIELDS:
        if field_name not in numeric_values:
            continue
        bench = get_benchmark(field_name)
        value = numeric_values[field_name]
        if not bench.is_within_valid_range(value):
            results.append(
                ValidationResult(
                    field_name,
                    True,
                    f"WARNING: {value:.3f} is outside the typical industry range "
                    f"[{bench.min_valid_value}, {bench.max_valid_value}] (industry value {bench.industry_value})",
                )
            )
        else:
            results.append(
                ValidationResult(
                    field_name,
                    True,
                    f"benchmark: industry value {bench.industry_value}, project value {value:.3f}",
                )
            )

    return results


def has_errors(results: List[ValidationResult]) -> bool:
    """Return True if any validation result is an error."""
    return any(not result.is_valid for result in results)
