"""Range checks, logical consistency checks and industry benchmark values."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

if TYPE_CHECKING:  # pragma: no cover
    from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    parameter_name: str
    min_value: float
    max_value: float


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    industry_value: float
    higher_is_better: bool


_RULES = [
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 1.0, 20000.0),
    ValidationRule("conversion_rate", 0.001, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 2000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 3000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.3),
    ValidationRule("initial_investment", 0.0, 100000000.0),
]

VALIDATION_RULES: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in _RULES}

# Benchmarks: gross_profit_margin is expressed in percent, other ratios as fractions.
BENCHMARKS: Dict[str, BenchmarkValue] = {
    b.metric_name: b
    for b in [
        BenchmarkValue("gross_profit_margin", 60.0, True),
        BenchmarkValue("ingredient_cost_ratio", 0.30, False),
        BenchmarkValue("packaging_cost_ratio", 0.05, False),
        BenchmarkValue("rent_to_revenue", 0.10, False),
        BenchmarkValue("labor_to_revenue", 0.25, False),
        BenchmarkValue("conversion_rate", 0.25, True),
        BenchmarkValue("payback_period_months", 24.0, False),
    ]
}


def validate_value(parameter_name: str, value: float) -> Optional[str]:
    """Return an error message when a value is outside its range, otherwise None."""
    rule = VALIDATION_RULES.get(parameter_name)
    if rule is None:
        return None
    if not rule.min_value <= value <= rule.max_value:
        return f"{parameter_name} must be between {rule.min_value} and {rule.max_value}"
    return None


def check_ranges(project: "Project") -> List[str]:
    errors: List[str] = []
    for name, rule in VALIDATION_RULES.items():
        message = validate_value(name, float(getattr(project, name)))
        if message:
            errors.append(message)
    if not project.categories:
        errors.append("at least one category proportion is required")
    for cat_name, ratio in project.categories.items():
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"category '{cat_name}' proportion must be between 0 and 1")
    if not project.name.strip():
        errors.append("project name is required")
    return errors


def check_consistency(project: "Project") -> List[str]:
    warnings: List[str] = []
    total_cost_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if total_cost_ratio >= 1.0:
        warnings.append("variable cost ratios (ingredient, packaging, commission, platform fee) reach or exceed 100% of revenue")
    elif total_cost_ratio >= 0.8:
        warnings.append("variable cost ratios leave less than 20% of revenue for fixed costs")
    if project.categories:
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            warnings.append(f"category proportions sum to {total:.2f}, not 1.00 (they will be normalized)")
    if project.conversion_rate > 0.5:
        warnings.append("in-store conversion rate above 50% is unusually high")
    if project.initial_investment <= 0:
        warnings.append("initial investment is zero; payback period will be 0")
    if project.ingredient_cost_ratio > BENCHMARKS["ingredient_cost_ratio"].industry_value:
        warnings.append("ingredient cost ratio is above the industry benchmark (30%)")
    if project.conversion_rate < BENCHMARKS["conversion_rate"].industry_value:
        warnings.append("conversion rate is below the industry benchmark (25%)")
    return warnings


def validate_project(project: "Project") -> Tuple[List[str], List[str]]:
    """Return ``(errors, warnings)`` for a project."""
    return check_ranges(project), check_consistency(project)
