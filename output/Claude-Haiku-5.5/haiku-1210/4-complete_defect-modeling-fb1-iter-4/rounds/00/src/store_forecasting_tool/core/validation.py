"""Range checks, logical consistency checks and benchmark comparison."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from ..config import BENCHMARK_HIGHER_IS_BETTER, BENCHMARKS


@dataclass
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    consistency_message: str


@dataclass
class BenchmarkValue:
    metric_name: str
    industry_value: float


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 500.0, "Average item price should be between 1 and 500 currency units."),
    ValidationRule("daily_customers", 0.0, 50000.0, "Daily customer exposure should be between 0 and 50000."),
    ValidationRule("conversion_rate", 0.0, 1.0, "Conversion rate is a fraction between 0 and 1 (0.25 = 25%)."),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "Ingredient cost ratio is a fraction of revenue (0.30 = 30%)."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "Packaging cost ratio is a fraction of revenue (0.04 = 4%)."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate is a fraction of revenue (0.18 = 18%)."),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate is a fraction of revenue (0.06 = 6%)."),
    ValidationRule("monthly_rent", 0.0, 1000000.0, "Monthly rent should be between 0 and 1000000."),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0, "Monthly labor cost should be between 0 and 1000000."),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0, "Monthly marketing cost should be between 0 and 1000000."),
    ValidationRule("initial_investment", 0.0, 10000000.0, "Initial investment should be between 0 and 10000000."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate should be between 0 and 50%."),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity coefficient should be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.0, 3.0, "Category influence factor should be between 0 and 3."),
]

BENCHMARK_VALUES: List[BenchmarkValue] = [
    BenchmarkValue(name, value) for name, value in BENCHMARKS.items()
]


def _format_metric(name: str, value: float) -> str:
    if name == "payback_period_months":
        return f"{value:.1f} months"
    return f"{value:.1%}"


def check_value_ranges(project) -> List[str]:
    """Return range violations as error messages."""
    errors: List[str] = []
    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name, None)
        if value is None:
            continue
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            errors.append(f"{rule.parameter_name} is not a number. {rule.consistency_message}")
            continue
        if numeric < rule.min_value or numeric > rule.max_value:
            errors.append(
                f"{rule.parameter_name}={numeric:g} is outside [{rule.min_value:g}, {rule.max_value:g}]. "
                f"{rule.consistency_message}"
            )
    for category, ratio in project.categories.items():
        if ratio < 0 or ratio > 1:
            errors.append(f"Category '{category}' proportion {ratio:g} must be between 0 and 1.")
    return errors


def check_consistency(project) -> List[str]:
    """Return logical consistency prompts as warning messages."""
    warnings: List[str] = []
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.2f}; they should sum to 1.00.")
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; the store is unlikely to be profitable."
        )
    if project.conversion_rate > 0 and project.daily_customers <= 0:
        warnings.append("Conversion rate is set but daily customer exposure is zero.")
    if project.daily_customers > 0 and project.conversion_rate <= 0:
        warnings.append("Daily customer exposure is set but conversion rate is zero; no orders will be forecast.")
    if project.platform_subsidy_rate > 0.20:
        warnings.append(
            f"Platform subsidy rate {project.platform_subsidy_rate:.0%} is unusually high (above 20%)."
        )
    for rule in project.tiered_cost_rules:
        if rule.discount_rate > 0.5:
            warnings.append(
                f"Tiered discount {rule.discount_rate:.0%} at threshold {rule.threshold:g} is unusually high."
            )
    if project.monthly_rent > 0 and project.initial_investment <= 0:
        warnings.append("Monthly rent is set but initial investment is zero; check the investment input.")
    return warnings


def validate_project(project) -> Dict[str, List[str]]:
    """Validate a project. Returns {"errors": [...], "warnings": [...]}."""
    return {
        "errors": check_value_ranges(project),
        "warnings": check_consistency(project),
    }


def compare_with_benchmarks(metrics: Dict[str, float]) -> List[str]:
    """Compare metrics against industry benchmarks and return readable messages."""
    messages: List[str] = []
    for name, value in metrics.items():
        if name not in BENCHMARKS or value is None:
            continue
        benchmark = BENCHMARKS[name]
        higher_is_better = BENCHMARK_HIGHER_IS_BETTER.get(name, True)
        if name == "payback_period_months" and value < 0:
            messages.append("payback_period_months: the store never pays back (below benchmark: fail)")
            continue
        meets = value >= benchmark if higher_is_better else value <= benchmark
        status = "meets" if meets else "does not meet"
        messages.append(
            f"{name}: {_format_metric(name, value)} {status} the industry benchmark "
            f"of {_format_metric(name, benchmark)}"
        )
    return messages
