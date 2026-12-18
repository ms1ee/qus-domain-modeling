"""Range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float
    message: str


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    industry: str
    higher_is_better: bool = False


VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be within [-180, 180]"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be within [-90, 90]"),
    ValidationRule("avg_item_price", 0.01, 10000.0, "Average item price must be positive and realistic"),
    ValidationRule("daily_customers", 1.0, 1000000.0, "Daily passenger flow must be between 1 and 1,000,000"),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be within [0, 1]"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "Ingredient cost ratio must be within [0, 1]"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "Packaging cost ratio must be within [0, 0.5]"),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "Monthly rent must be non-negative"),
    ValidationRule("monthly_labor_cost", 0.0, 100000000.0, "Monthly labor cost must be non-negative"),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "Monthly marketing cost must be non-negative"),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be within [0, 0.5]"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be within [0, 0.5]"),
    ValidationRule("initial_investment", 0.0, 100000000.0, "Initial investment must be non-negative"),
    ValidationRule("subsidy_rate", 0.0, 0.5, "Platform subsidy rate must be within [0, 0.5]"),
    ValidationRule("price_elasticity", 0.0, 10.0, "Price elasticity must be within [0, 10]"),
)

BENCHMARKS: Tuple[BenchmarkValue, ...] = (
    BenchmarkValue("ingredient_cost_ratio", 0.30, "Chain quick-service restaurants"),
    BenchmarkValue("packaging_cost_ratio", 0.04, "Chain quick-service restaurants"),
    BenchmarkValue("commission_rate", 0.18, "Food delivery platforms"),
    BenchmarkValue("platform_fee_rate", 0.06, "Food delivery platforms"),
    BenchmarkValue("conversion_rate", 0.30, "Chain restaurants (in-store conversion)", higher_is_better=True),
)


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Return (errors, warnings) for a project."""
    errors: List[str] = []
    warnings: List[str] = []

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name, None)
        if value is None:
            continue
        if not (rule.min_value <= float(value) <= rule.max_value):
            errors.append(f"{rule.message} (got {value})")

    if not project.categories:
        errors.append("At least one category is required")
    else:
        total = sum(project.categories.values())
        if any(v < 0 for v in project.categories.values()):
            errors.append("Category proportions must be non-negative")
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.3f}; expected 1.0 (will be normalized)")

    cost_ratio_sum = (
        project.ingredient_cost_ratio + project.packaging_cost_ratio
        + project.commission_rate + project.platform_fee_rate
    )
    if cost_ratio_sum >= 1.0:
        errors.append("Variable cost ratios (ingredient, packaging, commission, platform fee) must sum to less than 1")

    if project.monthly_rent == 0 and project.initial_investment > 0:
        warnings.append("Monthly rent is zero while an initial investment is set; check the inputs")
    if project.longitude == 0.0 and project.latitude == 0.0:
        warnings.append("Coordinates are (0, 0); please confirm the physical location")
    if project.conversion_rate > 0.8:
        warnings.append("In-store conversion rate above 80% is unusually high")

    return errors, warnings


def compare_with_benchmarks(project) -> List[str]:
    """Compare project metrics with industry benchmarks and describe deviations."""
    messages: List[str] = []
    for bench in BENCHMARKS:
        value = getattr(project, bench.metric_name, None)
        if value is None:
            continue
        value = float(value)
        if bench.higher_is_better:
            if value < bench.value:
                messages.append(
                    f"{bench.metric_name} {value:.2%} is below the {bench.industry} benchmark {bench.value:.2%}"
                )
        else:
            if value > bench.value:
                messages.append(
                    f"{bench.metric_name} {value:.2%} is above the {bench.industry} benchmark {bench.value:.2%}"
                )
    return messages
