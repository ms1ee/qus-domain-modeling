"""Parameter range checks, logical consistency checks and industry benchmarks."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationRule:
    """Allowed numeric range of a project parameter."""

    parameter_name: str
    min_value: float
    max_value: float


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule("avg_item_price", 1.0, 1000.0),
    ValidationRule("daily_customers", 0.0, 100000.0),
    ValidationRule("conversion_rate", 0.0, 1.0),
    ValidationRule("ingredient_cost_ratio", 0.0, 1.0),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5),
    ValidationRule("monthly_rent", 0.0, 1000000.0),
    ValidationRule("monthly_labor_cost", 0.0, 2000000.0),
    ValidationRule("monthly_marketing_cost", 0.0, 1000000.0),
    ValidationRule("commission_rate", 0.0, 0.5),
    ValidationRule("platform_fee_rate", 0.0, 0.5),
    ValidationRule("initial_investment", 0.0, 50000000.0),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5),
    ValidationRule("price_elasticity", 0.0, 5.0),
    ValidationRule("category_influence_factor", 0.5, 2.0),
)

# Industry-standard benchmark values for critical metrics.
BENCHMARKS: dict[str, float] = {
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "labor_cost_ratio": 0.25,
    "rent_cost_ratio": 0.12,
    "gross_profit_margin": 0.60,
    "conversion_rate": 0.15,
    "payback_period_months": 24.0,
}


def get_rule(parameter_name: str) -> ValidationRule | None:
    """Return the validation rule for a parameter name, if defined."""
    for rule in VALIDATION_RULES:
        if rule.parameter_name == parameter_name:
            return rule
    return None


def validate_project(project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Errors indicate values outside allowed
    ranges or contradictory data; warnings are logical consistency prompts and
    benchmark comparisons.
    """
    errors: list[str] = []
    warnings: list[str] = []

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name, None)
        if value is None:
            continue
        number = float(value)
        if not rule.min_value <= number <= rule.max_value:
            errors.append(
                f"{rule.parameter_name}={number} is outside the allowed range "
                f"[{rule.min_value}, {rule.max_value}]"
            )

    if not str(project.name).strip():
        errors.append("project name must not be empty")

    if not project.categories:
        errors.append("at least one category is required")
    else:
        values = [float(v) for v in project.categories.values()]
        if any(v < 0 for v in values):
            errors.append("category proportions must not be negative")
        total = sum(values)
        if abs(total - 1.0) > 0.01:
            warnings.append(
                f"category proportions sum to {total:.3f}; they will be normalised to 1"
            )

    variable_ratio = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"variable cost ratios sum to {variable_ratio:.2f}, which is at least 100% of price"
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"variable cost ratios sum to {variable_ratio:.2f}; margins will be very thin"
        )

    if float(project.daily_customers) <= 0:
        warnings.append("daily passing customers is zero; no orders can be forecast")
    if float(project.initial_investment) <= 0:
        warnings.append("initial investment is zero; payback period is not meaningful")
    if float(project.ingredient_cost_ratio) > BENCHMARKS["ingredient_cost_ratio"]:
        warnings.append(
            f"ingredient cost ratio {project.ingredient_cost_ratio:.2%} exceeds benchmark "
            f"{BENCHMARKS['ingredient_cost_ratio']:.0%}"
        )
    if float(project.conversion_rate) < BENCHMARKS["conversion_rate"]:
        warnings.append(
            f"conversion rate {project.conversion_rate:.2%} is below benchmark "
            f"{BENCHMARKS['conversion_rate']:.0%}"
        )
    if float(project.platform_subsidy_rate) > 0.2:
        warnings.append("platform subsidy rate above 20% is unusually high")

    return errors, warnings


def is_valid(project) -> bool:
    """Return True when the project has no validation errors."""
    errors, _ = validate_project(project)
    return not errors
