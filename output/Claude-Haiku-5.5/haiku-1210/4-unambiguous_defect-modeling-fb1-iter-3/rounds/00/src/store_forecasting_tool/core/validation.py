"""Range checks and logical consistency prompts for project parameters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .benchmarks import get_benchmark
from .project_models import Project


@dataclass(frozen=True)
class ValidationRule:
    """Range rule for a single project field."""

    field_name: str
    min_value: Optional[float]
    max_value: Optional[float]
    consistency_prompt: str = ""


VALIDATION_RULES = (
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90."),
    ValidationRule("avg_item_price", 0.01, 1000.0, "Check the average item price against the local menu."),
    ValidationRule("daily_customers", 0.0, 100000.0, "Daily exposure should reflect passing customers per day."),
    ValidationRule("conversion_rate", 0.0, 1.0, "Conversion rate is a fraction, e.g. 0.2 for 20%."),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9, "Ingredient cost is a share of the selling price."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.3, "Packaging cost is a share of the selling price."),
    ValidationRule("monthly_rent", 0.0, 10000000.0, "Monthly rent must not be negative."),
    ValidationRule("monthly_labor_cost", 0.0, 10000000.0, "Monthly labor cost must not be negative."),
    ValidationRule("monthly_marketing_cost", 0.0, 10000000.0, "Monthly marketing cost must not be negative."),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission is a share of the selling price."),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee is a share of the selling price."),
    ValidationRule("initial_investment", 0.0, 1000000000.0, "Initial investment must not be negative."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Subsidy rate is typically 0-50%."),
    ValidationRule("price_elasticity", 0.0, 5.0, "Price elasticity is typically between 0 and 5."),
)


@dataclass
class ValidationResult:
    """Errors block analysis quality; warnings are consistency prompts."""

    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def is_valid(self) -> bool:
        return not self.errors


def validate_project(project: Project) -> ValidationResult:
    """Run range checks and logical consistency checks on a project."""
    result = ValidationResult()

    for rule in VALIDATION_RULES:
        value = float(getattr(project, rule.field_name))
        below = rule.min_value is not None and value < rule.min_value
        above = rule.max_value is not None and value > rule.max_value
        if below or above:
            result.errors.append(
                f"{rule.field_name} = {value:g} is outside the allowed range "
                f"[{rule.min_value:g}, {rule.max_value:g}]. {rule.consistency_prompt}"
            )

    if not project.categories:
        result.errors.append("At least one category composition entry is required.")
    else:
        for name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                result.errors.append(f"Category '{name}' proportion {ratio:g} must be between 0 and 1.")
        total = sum(v for v in project.categories.values() if v > 0)
        if abs(total - 1.0) > 0.01:
            result.warnings.append(
                f"Category proportions sum to {total * 100:.1f}%; they are normalised automatically. "
                "Check the composition for consistency."
            )

    for name, factor in project.category_influence_factors.items():
        if factor < 0:
            result.errors.append(f"Category influence factor for '{name}' must not be negative.")

    variable_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_total >= 0.9:
        result.errors.append(
            f"Variable cost ratios total {variable_total * 100:.1f}% of revenue, leaving almost no contribution margin."
        )
    elif variable_total > 0.75:
        result.warnings.append(
            f"Variable cost ratios total {variable_total * 100:.1f}% of revenue; margins will be very thin."
        )

    conversion_benchmark = get_benchmark("conversion_rate")
    if project.conversion_rate > 2 * conversion_benchmark:
        result.warnings.append(
            f"In-store conversion {project.conversion_rate * 100:.1f}% is well above the "
            f"{conversion_benchmark * 100:.0f}% benchmark; confirm the assumption."
        )

    return result
