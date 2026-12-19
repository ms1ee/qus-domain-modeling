"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from .project_models import Project

KNOWN_BUSINESS_CIRCLE_TYPES: Tuple[str, ...] = (
    "commercial",
    "office",
    "residential",
    "university",
    "transport hub",
    "tourist",
    "community",
)

# field -> (min, max, human-readable label)
RANGE_RULES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude (degrees)"),
    "latitude": (-90.0, 90.0, "Latitude (degrees)"),
    "avg_item_price": (1.0, 500.0, "Average customer unit price (CNY)"),
    "daily_customers": (0.0, 100000.0, "Daily customer flow (people/day)"),
    "conversion_rate": (0.0, 1.0, "Order conversion rate (0-1)"),
    "ingredient_cost_ratio": (0.0, 0.8, "Ingredient cost ratio (0-1)"),
    "packaging_cost_ratio": (0.0, 0.3, "Packaging cost ratio (0-1)"),
    "monthly_rent": (0.0, 1_000_000.0, "Monthly rent (CNY)"),
    "monthly_labor_cost": (0.0, 2_000_000.0, "Monthly labor cost (CNY)"),
    "monthly_marketing_cost": (0.0, 1_000_000.0, "Monthly marketing cost (CNY)"),
    "commission_rate": (0.0, 0.5, "Delivery commission rate (0-1)"),
    "platform_fee_rate": (0.0, 0.5, "Platform fee rate (0-1)"),
    "initial_investment": (0.0, 100_000_000.0, "Initial investment (CNY)"),
}


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for an input metric."""

    metric_name: str
    value: float
    low: float
    high: float
    industry: str


INDUSTRY_LABEL = "Chain quick-service restaurants (China)"

BENCHMARKS: Tuple[BenchmarkValue, ...] = (
    BenchmarkValue("ingredient_cost_ratio", 0.30, 0.28, 0.36, INDUSTRY_LABEL),
    BenchmarkValue("packaging_cost_ratio", 0.04, 0.02, 0.05, INDUSTRY_LABEL),
    BenchmarkValue("commission_rate", 0.10, 0.05, 0.20, INDUSTRY_LABEL),
    BenchmarkValue("platform_fee_rate", 0.06, 0.03, 0.08, INDUSTRY_LABEL),
    BenchmarkValue("conversion_rate", 0.30, 0.20, 0.45, INDUSTRY_LABEL),
)


def validate_field(field: str, value: object) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    if field not in RANGE_RULES:
        return None
    lo, hi, label = RANGE_RULES[field]
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{label}: '{value}' is not a number"
    if math.isnan(number) or not (lo <= number <= hi):
        return f"{label} must be between {lo:g} and {hi:g}"
    return None


def validate_categories(categories: Mapping[str, float]) -> List[str]:
    """Check category names and three-level proportions."""
    errors: List[str] = []
    if not categories:
        errors.append("at least one category is required")
        return errors
    for name, ratio in categories.items():
        if not name:
            errors.append("category name must not be empty")
        if not (0.0 <= ratio <= 1.0):
            errors.append(f"category '{name}' proportion must be between 0 and 1")
    total = sum(categories.values())
    if abs(total - 1.0) > 0.01:
        errors.append(f"category proportions must sum to 1 (current sum {total:.3f})")
    return errors


def compare_with_benchmarks(project: Project) -> List[Dict[str, object]]:
    """Compare input metrics with industry benchmarks."""
    values = {
        "ingredient_cost_ratio": project.ingredient_cost_ratio,
        "packaging_cost_ratio": project.packaging_cost_ratio,
        "commission_rate": project.commission_rate,
        "platform_fee_rate": project.platform_fee_rate,
        "conversion_rate": project.conversion_rate,
    }
    rows: List[Dict[str, object]] = []
    for bench in BENCHMARKS:
        value = values[bench.metric_name]
        if value < bench.low:
            status = "below"
        elif value > bench.high:
            status = "above"
        else:
            status = "within"
        rows.append(
            {
                "metric": bench.metric_name,
                "value": value,
                "benchmark": bench.value,
                "low": bench.low,
                "high": bench.high,
                "status": status,
                "industry": bench.industry,
            }
        )
    return rows


def check_project(project: Project) -> Tuple[List[str], List[str]]:
    """Run range checks and consistency checks.

    Returns a tuple ``(errors, warnings)``. Errors make the project invalid;
    warnings are advisory prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("project name is required")
    if not project.city:
        errors.append("city is required")
    if not project.area:
        warnings.append("region (area) is empty")

    for field in RANGE_RULES:
        message = validate_field(field, getattr(project, field))
        if message:
            errors.append(message)

    errors.extend(validate_categories(project.categories))

    cost_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_sum >= 0.9:
        errors.append(
            "variable cost ratios (ingredients, packaging, commission, platform fee) "
            "leave less than 10% margin"
        )
    elif cost_sum >= 0.7:
        warnings.append(
            f"variable cost ratios total {cost_sum:.0%}; the unit margin is very thin"
        )

    if project.ingredient_cost_ratio > 0.4:
        warnings.append("ingredient cost ratio above 40% is unusually high")
    if project.business_circle_type.lower() not in KNOWN_BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "business district type is not a standard type "
            f"({', '.join(KNOWN_BUSINESS_CIRCLE_TYPES)})"
        )
    if project.daily_customers == 0:
        warnings.append("daily customer flow is zero; no orders can be forecast")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("coordinates are not set (0, 0)")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be 0")

    for row in compare_with_benchmarks(project):
        if row["status"] != "within":
            warnings.append(
                f"{row['metric']} = {float(row['value']):.2%} is {row['status']} the "
                f"benchmark range {float(row['low']):.0%}-{float(row['high']):.0%} "
                f"({row['industry']})"
            )

    return errors, warnings
