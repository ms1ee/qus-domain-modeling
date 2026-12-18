"""Input range checks, logical consistency prompts and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .project_models import Project

CATEGORY_SUM_TOLERANCE = 0.01


@dataclass(frozen=True)
class ValidationRule:
    """Numeric range rule for a project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark for a critical metric."""

    metric_name: str
    value: float
    source: str


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees"),
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price should be between 1 and 1000"),
    ValidationRule("daily_customers", 0.0, 10000.0, "Daily customer exposure should be between 0 and 10000"),
    ValidationRule("conversion_rate", 0.0, 1.0, "Order conversion rate must be a fraction between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9, "Ingredient cost ratio must be between 0 and 0.9"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0 and 0.3"),
    ValidationRule("monthly_rent", 0.0, 5_000_000.0, "Monthly rent must be between 0 and 5000000"),
    ValidationRule("monthly_labor_cost", 0.0, 5_000_000.0, "Monthly labor cost must be between 0 and 5000000"),
    ValidationRule("monthly_marketing_cost", 0.0, 2_000_000.0, "Monthly marketing cost must be between 0 and 2000000"),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be between 0 and 0.5"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be between 0 and 0.5"),
    ValidationRule("initial_investment", 0.0, 100_000_000.0, "Initial investment must be between 0 and 100000000"),
)

BENCHMARKS: tuple[BenchmarkValue, ...] = (
    BenchmarkValue("ingredient_cost_ratio", 0.32, "Chain restaurant average (30%-35% of revenue)"),
    BenchmarkValue("packaging_cost_ratio", 0.04, "Takeaway-heavy chain average (3%-5% of revenue)"),
    BenchmarkValue("conversion_rate", 0.50, "Typical order conversion of exposed customers in mature districts"),
    BenchmarkValue("commission_plus_platform_rate", 0.20, "Delivery commissions and platform fees (15%-25%)"),
    BenchmarkValue("labor_cost_ratio", 0.25, "Core personnel cost share of revenue (20%-25%)"),
    BenchmarkValue("rent_cost_ratio", 0.12, "Rent share of revenue (8%-12%)"),
    BenchmarkValue("gross_profit_margin", 0.60, "Gross margin after ingredients and packaging (60%-70%)"),
    BenchmarkValue("payback_period_months", 24.0, "Target store payback period (18-24 months)"),
)


def get_benchmark(metric_name: str) -> Optional[BenchmarkValue]:
    """Return the benchmark for a metric name, or None if not defined."""
    for benchmark in BENCHMARKS:
        if benchmark.metric_name == metric_name:
            return benchmark
    return None


def check_single_value(field_name: str, value: float) -> Optional[str]:
    """Return an error message if the value is outside its allowed range, else None."""
    for rule in VALIDATION_RULES:
        if rule.field_name == field_name:
            if not rule.min_value <= value <= rule.max_value:
                return f"{rule.message} (got {value})"
            return None
    return None


def check_ranges(project: Project) -> list[str]:
    """Range checks for all numeric project fields."""
    errors: list[str] = []
    for rule in VALIDATION_RULES:
        value = getattr(project, rule.field_name)
        message = check_single_value(rule.field_name, value)
        if message:
            errors.append(message)
    return errors


def check_required_text(project: Project) -> list[str]:
    """Ensure descriptive text fields are not empty."""
    errors: list[str] = []
    labels = {
        "name": project.name,
        "city": project.city,
        "area": project.area,
        "business_circle_type": project.business_circle_type,
    }
    for label, value in labels.items():
        if not value:
            errors.append(f"Field '{label}' cannot be empty")
    return errors


def check_categories(project: Project) -> list[str]:
    """Category proportions must be non-negative and sum to 100%."""
    if not project.categories:
        return ["At least one category proportion is required"]
    errors: list[str] = []
    if any(value < 0 for value in project.categories.values()):
        errors.append("Category proportions cannot be negative")
    total = project.category_ratio_sum()
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        errors.append(f"Category proportions sum to {total:.2%}; they must total 100%")
    return errors


def check_consistency(project: Project) -> list[str]:
    """Logical consistency prompts (returned as warnings)."""
    warnings: list[str] = []
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%}; the store can never break even"
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.1%}, leaving less than 20% contribution margin"
        )
    if project.conversion_rate == 0:
        warnings.append("Order conversion rate is zero; no orders will be forecast")
    if project.daily_customers == 0:
        warnings.append("Daily customer exposure is zero; no orders will be forecast")
    if project.latitude == 0 and project.longitude == 0:
        warnings.append("Coordinates are (0, 0); please verify the store location")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; the payback period will be zero")
    if len(project.categories) == 1:
        warnings.append("Only one product category is defined; category diversity is low")
    return warnings


def benchmark_comparison(project: Project) -> list[str]:
    """Compare critical metrics with industry benchmarks."""
    messages: list[str] = []
    ingredient = get_benchmark("ingredient_cost_ratio")
    if ingredient and project.ingredient_cost_ratio > ingredient.value * 1.1:
        messages.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio:.1%} is above the benchmark "
            f"{ingredient.value:.0%} ({ingredient.source})"
        )
    packaging = get_benchmark("packaging_cost_ratio")
    if packaging and project.packaging_cost_ratio > packaging.value * 1.5:
        messages.append(
            f"Packaging cost ratio {project.packaging_cost_ratio:.1%} is above the benchmark "
            f"{packaging.value:.0%}"
        )
    conversion = get_benchmark("conversion_rate")
    if conversion and 0 < project.conversion_rate < conversion.value * 0.8:
        messages.append(
            f"Order conversion rate {project.conversion_rate:.1%} is below the benchmark "
            f"{conversion.value:.0%}"
        )
    channel = get_benchmark("commission_plus_platform_rate")
    channel_rate = project.commission_rate + project.platform_fee_rate
    if channel and channel_rate > channel.value:
        messages.append(
            f"Delivery commission plus platform fee {channel_rate:.1%} is above the benchmark "
            f"{channel.value:.0%}"
        )
    return messages


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project.

    Errors block saving or analysis; warnings are consistency prompts the user may accept.
    """
    errors = check_required_text(project) + check_ranges(project) + check_categories(project)
    warnings = check_consistency(project) + benchmark_comparison(project)
    return errors, warnings
