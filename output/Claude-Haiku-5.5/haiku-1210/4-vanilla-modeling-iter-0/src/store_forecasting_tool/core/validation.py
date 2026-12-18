"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    field_name: str
    min_value: float
    max_value: float
    consistency_message: str


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    industry_value: float
    unit: str


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("avg_item_price", 1.0, 500.0, "Average item price should be between 1 and 500 CNY."),
    ValidationRule("daily_customers", 1.0, 10000.0, "Daily customers should be between 1 and 10000."),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be between 0 and 1."),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "Ingredient cost ratio must be between 0 and 1."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "Packaging cost ratio should be between 0 and 0.5."),
    ValidationRule("monthly_rent", 0.0, 1_000_000.0, "Monthly rent must be between 0 and 1,000,000."),
    ValidationRule("monthly_labor_cost", 0.0, 1_000_000.0, "Monthly labor cost must be between 0 and 1,000,000."),
    ValidationRule("monthly_marketing_cost", 0.0, 1_000_000.0, "Monthly marketing cost must be between 0 and 1,000,000."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate should be between 0 and 0.5."),
    ValidationRule("platform_fee_rate", 0.0, 0.3, "Platform fee rate should be between 0 and 0.3."),
    ValidationRule("initial_investment", 0.0, 10_000_000.0, "Initial investment must be between 0 and 10,000,000."),
    ValidationRule("subsidy_rate", 0.0, 0.5, "Platform subsidy rate should be between 0 and 0.5."),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity coefficient should be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.1, 3.0, "Category influence factor should be between 0.1 and 3."),
)

BENCHMARKS: tuple[Benchmark, ...] = (
    Benchmark("ingredient_cost_ratio", 0.30, "ratio of item price"),
    Benchmark("packaging_cost_ratio", 0.04, "ratio of item price"),
    Benchmark("commission_rate", 0.10, "ratio of order amount"),
    Benchmark("platform_fee_rate", 0.06, "ratio of order amount"),
    Benchmark("conversion_rate", 0.30, "ratio of exposed customers"),
    Benchmark("subsidy_rate", 0.05, "ratio of item price"),
)

BENCHMARK_TOLERANCE = 0.5


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value))


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a project. Errors mean invalid input; warnings mean inconsistency."""
    errors: list[str] = []
    warnings: list[str] = []

    if not project.name or not project.name.strip():
        errors.append("Project name must not be empty.")
    if not project.city or not project.city.strip():
        warnings.append("City is empty.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.field_name, None)
        if not _is_number(value):
            errors.append(f"{rule.field_name} must be a finite number.")
            continue
        if not rule.min_value <= float(value) <= rule.max_value:
            errors.append(f"{rule.field_name}={value}: {rule.consistency_message}")

    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        for cname, ratio in project.categories.items():
            if not _is_number(ratio) or not 0.0 <= float(ratio) <= 1.0:
                errors.append(f"Category '{cname}' proportion must be between 0 and 1.")
        total = sum(float(v) for v in project.categories.values() if _is_number(v))
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total:.3f}; they must sum to 1.00.")

    variable_ratio = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.2f}; the contribution margin is very thin."
        )

    fixed_monthly = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
    revenue_ceiling = project.daily_customers * project.avg_item_price * 30
    if fixed_monthly > 0 and revenue_ceiling < fixed_monthly:
        warnings.append(
            "Even at full price for every expected customer, monthly revenue is below fixed operating costs."
        )

    if project.subsidy_rate > 0.2:
        warnings.append("Platform subsidy rate above 20% is unusually high; check the assumption.")

    warnings.extend(benchmark_warnings(project))
    return errors, warnings


def benchmark_warnings(project: Project) -> list[str]:
    """Compare critical metrics with industry benchmarks and report large deviations."""
    messages: list[str] = []
    for bench in BENCHMARKS:
        value = getattr(project, bench.metric_name, None)
        if not _is_number(value) or bench.industry_value <= 0:
            continue
        deviation = abs(float(value) - bench.industry_value) / bench.industry_value
        if deviation > BENCHMARK_TOLERANCE:
            messages.append(
                f"{bench.metric_name} = {float(value):.3f} deviates more than "
                f"{BENCHMARK_TOLERANCE:.0%} from the industry benchmark "
                f"{bench.industry_value:.3f} ({bench.unit})."
            )
    return messages


def benchmark_table(project: Project) -> list[tuple[str, float, float, str]]:
    """Return rows (metric, project value, benchmark value, unit) for display."""
    rows = []
    for bench in BENCHMARKS:
        value = getattr(project, bench.metric_name, 0.0)
        rows.append((bench.metric_name, float(value), bench.industry_value, bench.unit))
    return rows
