"""Parameter range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Numeric range rule for one project attribute."""

    rule_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class Benchmark:
    """Industry benchmark value for a critical metric."""

    metric_name: str
    benchmark_value: float
    unit: str


VALIDATION_RULES = (
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    ValidationRule("avg_item_price", 1.0, 500.0, "Average item price should be between 1 and 500."),
    ValidationRule("daily_customers", 0.0, 50000.0, "Daily passing customers must be between 0 and 50000."),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be between 0% and 100%."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.8, "Ingredient cost ratio must be between 0% and 80%."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0% and 30%."),
    ValidationRule("monthly_rent", 0.0, 1_000_000.0, "Monthly rent must be between 0 and 1,000,000."),
    ValidationRule("monthly_labor_cost", 0.0, 1_000_000.0, "Monthly labor cost must be between 0 and 1,000,000."),
    ValidationRule("monthly_marketing_cost", 0.0, 1_000_000.0, "Monthly marketing cost must be between 0 and 1,000,000."),
    ValidationRule("commission_rate", 0.0, 0.4, "Platform commission rate must be between 0% and 40%."),
    ValidationRule("platform_fee_rate", 0.0, 0.2, "Platform fee rate must be between 0% and 20%."),
    ValidationRule("initial_investment", 0.0, 10_000_000.0, "Initial investment must be between 0 and 10,000,000."),
)

FORECAST_RULES = (
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be between 0% and 50%."),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, "Price elasticity coefficient must be between 0 and 5."),
    ValidationRule("category_influence_factor", 0.5, 1.5, "Category influence factor must be between 0.5 and 1.5."),
)

BENCHMARKS = (
    Benchmark("ingredient_cost_ratio", 0.30, "ratio of unit price"),
    Benchmark("packaging_cost_ratio", 0.05, "ratio of unit price"),
    Benchmark("commission_rate", 0.15, "ratio of unit price"),
    Benchmark("platform_fee_rate", 0.06, "ratio of unit price"),
    Benchmark("conversion_rate", 0.25, "ratio of visitors"),
    Benchmark("payback_period_months", 24.0, "months"),
    Benchmark("gross_profit_margin", 0.60, "ratio of revenue"),
)


def get_benchmark(metric_name: str) -> Benchmark:
    """Return the industry benchmark for a metric; raises KeyError if none is defined."""
    for benchmark in BENCHMARKS:
        if benchmark.metric_name == metric_name:
            return benchmark
    raise KeyError(f"No benchmark defined for metric '{metric_name}'")


def check_range(rule: ValidationRule, value: float) -> Optional[str]:
    """Return an error message when value is outside the rule range, else None."""
    if value < rule.min_value or value > rule.max_value:
        return f"{rule.rule_name}={value:g}: {rule.message}"
    return None


@dataclass
class ValidationResult:
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def validate_project(project: Project) -> ValidationResult:
    """Run range checks, logical consistency checks and benchmark comparisons."""
    result = ValidationResult()

    for rule in VALIDATION_RULES:
        message = check_range(rule, float(getattr(project, rule.rule_name)))
        if message:
            result.errors.append(message)

    for rule in FORECAST_RULES:
        message = check_range(rule, float(getattr(project.forecast_model, rule.rule_name)))
        if message:
            result.errors.append(message)

    if not project.categories:
        result.errors.append("At least one category proportion is required.")
    else:
        total = sum(project.categories.values())
        if any(value < 0 for value in project.categories.values()):
            result.errors.append("Category proportions cannot be negative.")
        if abs(total - 1.0) > 0.01:
            result.errors.append(
                f"Category proportions must sum to 100%; current sum is {total:.2%}."
            )

    cost_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio_sum >= 1.0:
        result.errors.append(
            f"Variable cost ratios sum to {cost_ratio_sum:.1%}, which leaves no contribution margin."
        )
    elif cost_ratio_sum > 0.6:
        result.warnings.append(
            f"Variable cost ratios sum to {cost_ratio_sum:.1%}; contribution margin is very thin."
        )

    if project.conversion_rate * project.daily_customers <= 0:
        result.warnings.append("Conversion rate or daily customers is zero; no orders can be forecast.")
    if project.initial_investment <= 0:
        result.warnings.append("Initial investment is zero; payback period will be zero.")
    if project.monthly_rent + project.monthly_labor_cost <= 0:
        result.warnings.append("Rent and labor costs are both zero; please confirm the cost inputs.")

    for metric in ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate"):
        benchmark = get_benchmark(metric)
        value = float(getattr(project, metric))
        if value > benchmark.benchmark_value * 1.5:
            result.warnings.append(
                f"{metric} {value:.1%} is well above the industry benchmark of "
                f"{benchmark.benchmark_value:.1%}."
            )

    conversion_benchmark = get_benchmark("conversion_rate")
    if project.conversion_rate < conversion_benchmark.benchmark_value:
        result.warnings.append(
            f"conversion_rate {project.conversion_rate:.1%} is below the industry benchmark of "
            f"{conversion_benchmark.benchmark_value:.1%}."
        )

    return result
