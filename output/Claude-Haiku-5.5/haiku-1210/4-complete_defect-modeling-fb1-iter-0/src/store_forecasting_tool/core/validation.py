"""Range checks, logical consistency prompts and industry benchmarks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from .project_models import Project


@dataclass
class ValidationRule:
    """Numeric range rule for a project field."""

    field_name: str
    min_value: float
    max_value: float
    message: str


@dataclass
class BenchmarkValue:
    """Industry benchmark value for a critical metric."""

    metric_name: str
    value: float


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90"),
    ValidationRule("avg_item_price", 0.01, 1000.0, "Average item price must be between 0.01 and 1000"),
    ValidationRule("daily_customers", 0.0, 100000.0, "Daily exposed customers must be between 0 and 100000"),
    ValidationRule("conversion_rate", 0.0, 1.0, "In-store conversion rate must be between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0, "Ingredient cost ratio must be between 0 and 1"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost ratio must be between 0 and 0.3"),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "Monthly rent must be between 0 and 10000000"),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "Monthly labor cost must be between 0 and 10000000"),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "Monthly marketing cost must be between 0 and 10000000"),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate must be between 0 and 0.5"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate must be between 0 and 0.5"),
    ValidationRule("initial_investment", 0.0, 100000000.0, "Initial investment must be between 0 and 100000000"),
]

# Benchmark (typical industry value) for critical metrics.
INDUSTRY_BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.33),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.04),
    "conversion_rate": BenchmarkValue("conversion_rate", 0.30),
    "commission_rate": BenchmarkValue("commission_rate", 0.05),
    "platform_fee_rate": BenchmarkValue("platform_fee_rate", 0.06),
}

# Acceptable industry ranges for benchmarked metrics.
BENCHMARK_RANGES: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "conversion_rate": (0.20, 0.45),
    "commission_rate": (0.0, 0.20),
    "platform_fee_rate": (0.0, 0.20),
}


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors make the input invalid,
    warnings are logical consistency prompts or benchmark deviations.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name is required")
    if not project.city:
        errors.append("City is required")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.field_name)
        if not (rule.min_value <= value <= rule.max_value):
            errors.append(f"{rule.message} (got {value})")

    if not project.categories:
        errors.append("At least one category is required")
    else:
        if any(value < 0 for value in project.categories.values()):
            errors.append("Category proportions cannot be negative")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"Category proportions sum to {total:.2%}, expected 100%")

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.2%}, leaving under 10% contribution margin"
        )
    if project.conversion_rate == 0:
        warnings.append("In-store conversion rate is zero; no orders will be forecast")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period is not meaningful")

    for name, (low, high) in BENCHMARK_RANGES.items():
        value = getattr(project, name)
        if value < low or value > high:
            warnings.append(
                f"{name} = {value:.2f} is outside industry benchmark range {low:.2f}-{high:.2f}"
            )

    return errors, warnings
