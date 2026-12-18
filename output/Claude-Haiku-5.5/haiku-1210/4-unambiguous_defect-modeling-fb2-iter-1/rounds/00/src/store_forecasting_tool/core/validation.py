"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Range rule for a single input parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    consistency_message: str


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry-standard benchmark for a critical metric."""

    metric_name: str
    value: float
    source: str


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price must be a positive menu price."),
    ValidationRule("daily_customers", 0.0, 20000.0, "Daily customer exposure must be a non-negative count."),
    ValidationRule("conversion_rate", 0.0, 1.0, "Conversion rate must be between 0% and 100%."),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.80, "Ingredient cost ratio must be a share of the item price."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.20, "Packaging cost ratio must be a share of the item price."),
    ValidationRule("monthly_rent", 0.0, 1_000_000.0, "Monthly rent must be non-negative."),
    ValidationRule("monthly_labor_cost", 0.0, 2_000_000.0, "Monthly labor cost must be non-negative."),
    ValidationRule("monthly_marketing_cost", 0.0, 1_000_000.0, "Monthly marketing cost must be non-negative."),
    ValidationRule("commission_rate", 0.0, 0.30, "Commission rate must be a share of sales."),
    ValidationRule("platform_fee_rate", 0.0, 0.30, "Platform fee rate must be a share of sales."),
    ValidationRule("initial_investment", 0.0, 20_000_000.0, "Initial investment must be non-negative."),
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be within [-180, 180]."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be within [-90, 90]."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.50, "Platform subsidy rate should be between 0% and 50%."),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, "Price elasticity coefficient should be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.1, 3.0, "Category influence factor should be between 0.1 and 3.0."),
]

BENCHMARKS: Dict[str, BenchmarkValue] = {
    benchmark.metric_name: benchmark
    for benchmark in [
        BenchmarkValue("gross_profit_margin", 0.62, "Chain quick-service restaurant typical gross margin 55%-70%"),
        BenchmarkValue("ingredient_cost_ratio", 0.30, "Restaurant food cost benchmark 28%-35% of revenue"),
        BenchmarkValue("packaging_cost_ratio", 0.05, "Restaurant packaging cost benchmark 3%-7% of revenue"),
        BenchmarkValue("rent_to_revenue_ratio", 0.10, "Occupancy cost benchmark 8%-12% of revenue"),
        BenchmarkValue("labor_to_revenue_ratio", 0.25, "Core labor cost benchmark 20%-30% of revenue"),
        BenchmarkValue("conversion_rate", 0.30, "In-store conversion benchmark for chain stores"),
        BenchmarkValue("payback_period_months", 24.0, "Typical chain-store investment payback target"),
    ]
}

_RULES_BY_NAME: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in VALIDATION_RULES}


def benchmark_value(metric_name: str) -> float:
    """Return the numeric benchmark for a metric."""
    return BENCHMARKS[metric_name].value


def benchmark_comparison(metric_name: str, actual: float) -> str:
    """Describe how an actual metric compares with its industry benchmark."""
    benchmark = BENCHMARKS.get(metric_name)
    if benchmark is None:
        return "no benchmark available"
    if actual > benchmark.value:
        relation = "above"
    elif actual < benchmark.value:
        relation = "below"
    else:
        relation = "equal to"
    return f"{actual:.3f} is {relation} the benchmark {benchmark.value:.3f} ({benchmark.source})"


def check_parameter(parameter_name: str, value: Optional[float]) -> Optional[str]:
    """Return an error message if the value is missing or out of range, else None."""
    rule = _RULES_BY_NAME.get(parameter_name)
    if rule is None:
        return None
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return f"{parameter_name} is missing."
    if value < rule.min_value or value > rule.max_value:
        return (
            f"{parameter_name}={value} is outside [{rule.min_value}, {rule.max_value}]. "
            f"{rule.consistency_message}"
        )
    return None


def validate_project(project: Project) -> List[str]:
    """Run range and logical consistency checks; return human-readable messages."""
    messages: List[str] = []
    for rule in VALIDATION_RULES:
        message = check_parameter(rule.parameter_name, getattr(project, rule.parameter_name, None))
        if message:
            messages.append(message)

    if project.categories:
        if any(value < 0 for value in project.categories.values()):
            messages.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            messages.append(f"Category proportions sum to {total:.2%}, expected 100%.")
    else:
        messages.append("No category composition has been provided.")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        messages.append(
            f"Variable cost ratios add up to {variable_ratio:.0%} of the price; "
            "contribution margin is too thin to be viable."
        )
    if project.platform_fee_rate > 0 and project.commission_rate > 0.2 and project.platform_fee_rate > 0.2:
        messages.append("Commission and platform fee both exceed 20%; please confirm the fee structure.")
    return messages
