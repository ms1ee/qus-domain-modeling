"""Range checks and logical consistency checks for project parameters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from .project_models import BUSINESS_CIRCLE_FACTORS, Project


@dataclass
class ValidationRule:
    """A numeric range rule for a single project parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    message: str

    def check(self, value: float) -> Optional[str]:
        if value < self.min_value or value > self.max_value:
            return (
                f"{self.message} (got {value:g}, allowed "
                f"{self.min_value:g} to {self.max_value:g})"
            )
        return None


VALIDATION_RULES: List[ValidationRule] = [
    ValidationRule("avg_item_price", 1.0, 1000.0, "Average item price is outside the plausible range"),
    ValidationRule("daily_customers", 0.0, 20000.0, "Daily customer count is outside the plausible range"),
    ValidationRule("conversion_rate", 0.0, 1.0, "Order conversion rate must be between 0 and 1"),
    ValidationRule("ingredient_cost_ratio", 0.0, 0.9, "Ingredient cost ratio is outside the plausible range"),
    ValidationRule("packaging_cost_ratio", 0.0, 0.5, "Packaging cost ratio is outside the plausible range"),
    ValidationRule("commission_rate", 0.0, 0.5, "Commission rate is outside the plausible range"),
    ValidationRule("platform_fee_rate", 0.0, 0.5, "Platform fee rate is outside the plausible range"),
    ValidationRule("monthly_rent", 0.0, 1_000_000.0, "Monthly rent is outside the plausible range"),
    ValidationRule("monthly_labor_cost", 0.0, 1_000_000.0, "Monthly labor cost is outside the plausible range"),
    ValidationRule("monthly_marketing_cost", 0.0, 1_000_000.0, "Monthly marketing cost is outside the plausible range"),
    ValidationRule("initial_investment", 0.0, 100_000_000.0, "Initial investment is outside the plausible range"),
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180"),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90"),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5, "Platform subsidy rate is outside the plausible range"),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0, "Price elasticity coefficient is outside the plausible range"),
    ValidationRule("category_influence_factor", 0.0, 2.0, "Category influence factor is outside the plausible range"),
]


def validate_project(project: Project) -> List[str]:
    """Return validation messages prefixed with [ERROR] or [WARNING]."""
    messages: List[str] = []

    for rule in VALIDATION_RULES:
        problem = rule.check(float(getattr(project, rule.parameter_name)))
        if problem:
            messages.append(f"[ERROR] {problem}")

    if not project.name:
        messages.append("[ERROR] Store name must not be empty")

    # Category structure consistency.
    if not project.categories:
        messages.append("[WARNING] No category proportions have been entered")
    else:
        total = sum(project.categories.values())
        if any(v < 0 or v > 1 for v in project.categories.values()):
            messages.append("[ERROR] Each category proportion must be between 0 and 1")
        if abs(total - 1.0) > 0.02:
            messages.append(
                f"[WARNING] Category proportions sum to {total:.2f}, expected 1.00"
            )

    # Variable cost structure consistency.
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        messages.append(
            f"[ERROR] Variable cost ratios total {variable_ratio:.0%}, which leaves no contribution margin"
        )
    elif variable_ratio > 0.85:
        messages.append(
            f"[WARNING] Variable cost ratios total {variable_ratio:.0%}, leaving a very thin contribution margin"
        )

    # Business district consistency.
    circle = project.business_circle_type.lower()
    if circle and not any(key in circle for key in BUSINESS_CIRCLE_FACTORS):
        messages.append(
            "[WARNING] Business district type is not recognised; default location factor 1.00 will be used"
        )

    if project.daily_customers == 0:
        messages.append("[WARNING] Daily customers is zero; predicted orders will be zero")
    if project.initial_investment == 0:
        messages.append("[WARNING] Initial investment is zero; payback period will be 0")

    return messages
