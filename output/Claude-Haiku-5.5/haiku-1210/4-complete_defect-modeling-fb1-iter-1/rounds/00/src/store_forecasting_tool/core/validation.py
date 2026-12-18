"""Range checks, logical consistency prompts and industry benchmarks.

This module has no runtime dependency on the project model so that it can be
imported by the model itself without circular imports.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

BUSINESS_CIRCLE_TYPES = (
    "office",
    "residential",
    "university",
    "shopping_mall",
    "tourist",
    "transport_hub",
    "street",
)


@dataclass(frozen=True)
class ValidationRule:
    """Allowed range and consistency hint for one input parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    consistency_message: str


VALIDATION_RULES: Dict[str, ValidationRule] = {
    rule.parameter_name: rule
    for rule in (
        ValidationRule("longitude", -180.0, 180.0,
                       "Longitude must be between -180 and 180 degrees."),
        ValidationRule("latitude", -90.0, 90.0,
                       "Latitude must be between -90 and 90 degrees."),
        ValidationRule("avg_item_price", 0.01, 10000.0,
                       "Average item price should be a positive CNY amount."),
        ValidationRule("daily_customers", 0.0, 100000.0,
                       "Daily customer exposure looks unrealistic; check the input."),
        ValidationRule("conversion_rate", 0.0, 1.0,
                       "Conversion rate is a fraction between 0 and 1 (e.g. 0.30)."),
        ValidationRule("ingredient_cost_ratio", 0.0, 1.0,
                       "Ingredient cost ratio is a fraction of revenue (e.g. 0.32)."),
        ValidationRule("packaging_cost_ratio", 0.0, 1.0,
                       "Packaging cost ratio is a fraction of revenue (e.g. 0.05)."),
        ValidationRule("monthly_rent", 0.0, 10000000.0,
                       "Monthly rent must be a non-negative CNY amount."),
        ValidationRule("monthly_labor_cost", 0.0, 50000000.0,
                       "Monthly labor cost must be a non-negative CNY amount."),
        ValidationRule("monthly_marketing_cost", 0.0, 10000000.0,
                       "Monthly marketing cost must be a non-negative CNY amount."),
        ValidationRule("commission_rate", 0.0, 1.0,
                       "Commission rate is a fraction of revenue (e.g. 0.06)."),
        ValidationRule("platform_fee_rate", 0.0, 1.0,
                       "Platform fee rate is a fraction of revenue (e.g. 0.006)."),
        ValidationRule("initial_investment", 0.0, 100000000.0,
                       "Initial investment must be a non-negative CNY amount."),
        ValidationRule("subsidy_rate", 0.0, 1.0,
                       "Platform subsidy rate is a fraction (default 0.05)."),
        ValidationRule("price_elasticity", 0.0, 10.0,
                       "Price elasticity coefficient is usually between 0 and 10 (default 1.5)."),
    )
}


def check_range(parameter_name: str, value: Any) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    rule = VALIDATION_RULES.get(parameter_name)
    if rule is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{parameter_name} must be a number, got {value!r}."
    if math.isnan(number) or math.isinf(number):
        return f"{parameter_name} must be a finite number."
    if number < rule.min_value or number > rule.max_value:
        return (
            f"{parameter_name}={number:g} is outside [{rule.min_value:g}, {rule.max_value:g}]. "
            f"{rule.consistency_message}"
        )
    return None


@dataclass(frozen=True)
class Benchmark:
    """Industry benchmark for a critical metric."""

    metric_name: str
    industry_value: float
    higher_is_better: bool
    description: str


BENCHMARKS: Dict[str, Benchmark] = {
    "gross_profit_margin": Benchmark(
        "gross_profit_margin", 0.55, True,
        "Revenue minus ingredient and packaging cost, as a share of revenue"),
    "net_profit_margin": Benchmark(
        "net_profit_margin", 0.08, True,
        "Net profit as a share of revenue"),
    "ingredient_cost_ratio": Benchmark(
        "ingredient_cost_ratio", 0.32, False,
        "Ingredient cost as a share of revenue"),
    "packaging_cost_ratio": Benchmark(
        "packaging_cost_ratio", 0.05, False,
        "Packaging cost as a share of revenue"),
    "labor_cost_ratio": Benchmark(
        "labor_cost_ratio", 0.22, False,
        "Labor cost as a share of revenue"),
    "rent_cost_ratio": Benchmark(
        "rent_cost_ratio", 0.10, False,
        "Rent as a share of revenue"),
    "payback_period_months": Benchmark(
        "payback_period_months", 24.0, False,
        "Months needed to recover the initial investment"),
}


def consistency_warnings(project: Any) -> List[str]:
    """Return logical consistency prompts for a project-like object."""
    warnings: List[str] = []

    total = sum(float(v) for v in project.categories.values())
    if abs(total - 1.0) > 0.01:
        warnings.append(
            f"Category proportions sum to {total:.1%}, expected 100%. "
            "Forecasts use normalized category weights."
        )

    if str(project.business_circle_type).strip().lower().replace(" ", "_") not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            f"Business district type '{project.business_circle_type}' is not a known type "
            f"({', '.join(BUSINESS_CIRCLE_TYPES)}); a neutral exposure factor is used."
        )

    if float(project.longitude) == 0.0 and float(project.latitude) == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the store location.")

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"Variable cost ratio is {variable_ratio:.1%} of revenue, which leaves no contribution margin."
        )

    if float(project.subsidy_rate) > 0.15:
        warnings.append("Platform subsidy rate above 15% is unusually high; check the assumption.")

    if float(project.conversion_rate) > 0.5:
        warnings.append("In-store conversion rate above 50% is above typical restaurant levels.")

    for name in project.category_influence:
        if name not in project.categories:
            warnings.append(f"Category influence factor refers to unknown category '{name}'.")

    fixed = float(project.monthly_rent) + float(project.monthly_labor_cost) + float(project.monthly_marketing_cost)
    rough_revenue = (
        float(project.daily_customers) * float(project.conversion_rate)
        * float(project.avg_item_price) * 30.0
    )
    if fixed > 0 and rough_revenue < fixed:
        warnings.append(
            "Rough monthly revenue estimate is below fixed operating costs; the store may not break even."
        )

    return warnings


def evaluate_benchmarks(metrics: Dict[str, float]) -> List[Dict[str, Any]]:
    """Compare metric values with industry benchmarks."""
    rows: List[Dict[str, Any]] = []
    for key, bench in BENCHMARKS.items():
        if key not in metrics:
            continue
        value = float(metrics[key])
        if key == "payback_period_months" and value < 0:
            status = "not recoverable"
        elif bench.higher_is_better:
            status = "meets benchmark" if value >= bench.industry_value else "below benchmark"
        else:
            status = "meets benchmark" if value <= bench.industry_value else "above benchmark"
        rows.append({
            "metric": key,
            "value": value,
            "industry_value": bench.industry_value,
            "status": status,
            "description": bench.description,
        })
    return rows
