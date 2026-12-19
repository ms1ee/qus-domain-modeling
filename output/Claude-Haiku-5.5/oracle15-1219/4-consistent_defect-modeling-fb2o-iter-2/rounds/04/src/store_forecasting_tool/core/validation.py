"""Range validation, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Numeric range rule for a single project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str

    def check(self, value: float) -> Optional[str]:
        """Return an error message when value is outside the allowed range."""
        if value < self.min_value or value > self.max_value:
            return (
                f"{self.field_name}: {self.message} "
                f"(allowed range {self.min_value} to {self.max_value})"
            )
        return None


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a critical metric."""

    metric_name: str
    value: float
    source: str


FIELD_RULES: Dict[str, ValidationRule] = {
    rule.field_name: rule
    for rule in [
        ValidationRule("longitude", -180.0, 180.0,
                       "Longitude must be between -180 and 180 degrees."),
        ValidationRule("latitude", -90.0, 90.0,
                       "Latitude must be between -90 and 90 degrees."),
        ValidationRule("avg_item_price", 1.0, 1000.0,
                       "Average item price must be a positive amount."),
        ValidationRule("daily_customers", 0.0, 100000.0,
                       "Daily customer flow must be non-negative."),
        ValidationRule("conversion_rate", 0.0, 1.0,
                       "Order conversion rate must be a fraction between 0 and 1."),
        ValidationRule("ingredient_cost_ratio", 0.0, 0.8,
                       "Ingredient cost ratio must be a fraction between 0 and 0.8."),
        ValidationRule("packaging_cost_ratio", 0.0, 0.3,
                       "Packaging cost ratio must be a fraction between 0 and 0.3."),
        ValidationRule("monthly_rent", 0.0, 1000000.0,
                       "Monthly rent must be non-negative."),
        ValidationRule("monthly_labor_cost", 0.0, 2000000.0,
                       "Monthly labor cost must be non-negative."),
        ValidationRule("monthly_marketing_cost", 0.0, 1000000.0,
                       "Monthly marketing cost must be non-negative."),
        ValidationRule("commission_rate", 0.0, 0.5,
                       "Commission rate must be a fraction between 0 and 0.5."),
        ValidationRule("platform_fee_rate", 0.0, 0.5,
                       "Platform fee rate must be a fraction between 0 and 0.5."),
        ValidationRule("initial_investment", 0.0, 50000000.0,
                       "Initial investment must be non-negative."),
    ]
}

BENCHMARKS: Dict[str, BenchmarkValue] = {
    item.metric_name: item
    for item in [
        BenchmarkValue("gross_profit_margin", 0.65,
                       "Chained quick-service restaurant industry average"),
        BenchmarkValue("ingredient_cost_ratio", 0.30,
                       "Chained quick-service restaurant industry median"),
        BenchmarkValue("packaging_cost_ratio", 0.04,
                       "Chained restaurant packaging benchmark"),
        BenchmarkValue("rent_to_revenue", 0.08,
                       "Prime-location rent benchmark (share of revenue)"),
        BenchmarkValue("labor_to_revenue", 0.25,
                       "Chained restaurant labor benchmark (share of revenue)"),
        BenchmarkValue("payback_period_months", 24.0,
                       "Typical restaurant store payback target"),
    ]
}


def validate_project(project: Project) -> List[str]:
    """Return a list of range/format errors. An empty list means valid."""
    errors: List[str] = []
    if not project.name:
        errors.append("Store name must not be empty.")
    for name, ratio in project.categories.items():
        if ratio < 0 or ratio > 1:
            errors.append(f"Category '{name}' ratio must be between 0 and 1.")
    for field_name, rule in FIELD_RULES.items():
        value = getattr(project, field_name)
        if not math.isfinite(value):
            errors.append(f"{field_name} must be a finite number.")
            continue
        message = rule.check(value)
        if message:
            errors.append(message)
    return errors


def consistency_warnings(project: Project) -> List[str]:
    """Return logical consistency prompts for the project inputs."""
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they should sum to 1.00."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            "Variable cost ratios leave less than 10% of each order as contribution."
        )
    if project.conversion_rate > 0.6:
        warnings.append(
            "Order conversion rate above 60% is unusually high for a chain store."
        )
    if project.monthly_rent > 0 and project.daily_customers == 0:
        warnings.append(
            "Rent is positive but daily customer flow is zero; check the inputs."
        )
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"].value * 1.5:
        warnings.append(
            "Ingredient cost ratio is more than 50% above the industry benchmark."
        )
    return warnings


def _safe_ratio(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def benchmark_comparison(
    project: Project, results: dict
) -> List[Tuple[str, float, float, str]]:
    """Compare critical metrics with industry benchmarks.

    Returns tuples of (metric, actual value, benchmark value, verdict).
    """
    revenue = float(results.get("monthly_revenue", 0.0))
    rows: List[Tuple[str, float, float, str]] = []

    gross_margin = float(results.get("gross_profit_margin", 0.0))
    bench = BENCHMARKS["gross_profit_margin"].value
    rows.append(("gross_profit_margin", gross_margin, bench,
                 "meets benchmark" if gross_margin >= bench else "below benchmark"))

    bench = BENCHMARKS["ingredient_cost_ratio"].value
    rows.append(("ingredient_cost_ratio", project.ingredient_cost_ratio, bench,
                 "meets benchmark" if project.ingredient_cost_ratio <= bench
                 else "above benchmark"))

    bench = BENCHMARKS["packaging_cost_ratio"].value
    rows.append(("packaging_cost_ratio", project.packaging_cost_ratio, bench,
                 "meets benchmark" if project.packaging_cost_ratio <= bench
                 else "above benchmark"))

    rent_ratio = _safe_ratio(project.monthly_rent, revenue)
    bench = BENCHMARKS["rent_to_revenue"].value
    rows.append(("rent_to_revenue", rent_ratio, bench,
                 "meets benchmark" if rent_ratio <= bench else "above benchmark"))

    labor_ratio = _safe_ratio(project.monthly_labor_cost, revenue)
    bench = BENCHMARKS["labor_to_revenue"].value
    rows.append(("labor_to_revenue", labor_ratio, bench,
                 "meets benchmark" if labor_ratio <= bench else "above benchmark"))

    payback = float(results.get("payback_period_months", math.inf))
    bench = BENCHMARKS["payback_period_months"].value
    rows.append(("payback_period_months", payback, bench,
                 "meets benchmark" if payback <= bench else "above benchmark"))
    return rows
