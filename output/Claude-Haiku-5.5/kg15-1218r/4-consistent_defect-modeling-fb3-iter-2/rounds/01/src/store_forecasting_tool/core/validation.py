"""Range checks, logical consistency prompts and industry benchmark values."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range for one input parameter."""

    parameter: str
    min_value: float
    max_value: float

    def check(self, value: float) -> Optional[str]:
        """Return an error message when the value is out of range, otherwise None."""
        if value < self.min_value or value > self.max_value:
            return (
                f"{self.parameter} = {value:g} is outside the allowed range "
                f"[{self.min_value:g}, {self.max_value:g}]"
            )
        return None


@dataclass(frozen=True)
class Benchmark:
    """Industry-standard reference value for a critical metric."""

    metric: str
    value: float
    description: str = ""


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 0.0, 200000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.8),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3),
    ValidationRule("monthly_rent", 0.0, 2000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 5000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 2000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.5),
    ValidationRule("initial_investment", 0.0, 10000000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5),
    ValidationRule("price_elasticity", 0.0, 5.0),
    ValidationRule("category_influence_factor", 0.0, 3.0),
)

BENCHMARKS: Tuple[Benchmark, ...] = (
    Benchmark("gross_profit_margin", 0.60, "Gross margin after variable costs"),
    Benchmark("ingredient_cost_ratio", 0.30, "Ingredients as share of unit price"),
    Benchmark("packaging_cost_ratio", 0.04, "Packaging as share of unit price"),
    Benchmark("commission_rate", 0.15, "Platform commission rate"),
    Benchmark("platform_fee_rate", 0.06, "Delivery / platform fee rate"),
    Benchmark("rent_ratio", 0.10, "Rent as share of revenue"),
    Benchmark("labor_ratio", 0.25, "Labour as share of revenue"),
    Benchmark("conversion_rate", 0.20, "In-store conversion rate"),
    Benchmark("payback_period_months", 36.0, "Target payback period in months"),
)


def get_rule(parameter: str) -> Optional[ValidationRule]:
    """Return the validation rule for a parameter, or None."""
    for rule in VALIDATION_RULES:
        if rule.parameter == parameter:
            return rule
    return None


def get_benchmark(metric: str) -> Optional[Benchmark]:
    """Return the benchmark for a metric, or None."""
    for benchmark in BENCHMARKS:
        if benchmark.metric == metric:
            return benchmark
    return None


def validate_project(project: Project) -> List[str]:
    """Run range checks and logical consistency checks; return human-readable messages."""
    messages: List[str] = []

    for rule in VALIDATION_RULES:
        if hasattr(project, rule.parameter):
            message = rule.check(float(getattr(project, rule.parameter)))
            if message:
                messages.append(message)

    if not project.categories:
        messages.append("At least one product category is required.")
    else:
        if any(value < 0 for value in project.categories.values()):
            messages.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            messages.append(
                f"Category proportions sum to {total * 100:.1f}%, expected 100%."
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        messages.append(
            f"Variable cost ratios total {variable_ratio * 100:.1f}% of price, "
            "leaving almost no contribution margin."
        )

    if project.initial_investment == 0:
        messages.append(
            "Initial investment is zero; the payback period cannot be meaningfully assessed."
        )

    if project.monthly_rent + project.monthly_labor_cost == 0:
        messages.append("Rent and labour costs are both zero; please confirm the cost inputs.")

    ingredient_benchmark = get_benchmark("ingredient_cost_ratio")
    if ingredient_benchmark and project.ingredient_cost_ratio > ingredient_benchmark.value:
        messages.append(
            f"Ingredient cost ratio {project.ingredient_cost_ratio * 100:.1f}% exceeds "
            f"the benchmark of {ingredient_benchmark.value * 100:.0f}%."
        )

    conversion_benchmark = get_benchmark("conversion_rate")
    if conversion_benchmark and project.conversion_rate < conversion_benchmark.value:
        messages.append(
            f"Conversion rate {project.conversion_rate * 100:.1f}% is below the benchmark "
            f"of {conversion_benchmark.value * 100:.0f}%."
        )

    return messages
