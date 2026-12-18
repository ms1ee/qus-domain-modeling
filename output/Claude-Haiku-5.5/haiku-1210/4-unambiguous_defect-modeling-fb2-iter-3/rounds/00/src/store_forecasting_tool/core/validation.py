"""Range checks and logical consistency checks for project parameters."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from .project_models import NUMERIC_FIELDS, Project, ValidationRule

VALIDATION_RULES: Tuple[ValidationRule, ...] = (
    ValidationRule("avg_item_price", 5.0, 500.0,
                   "Check the currency unit; typical chain item prices are 5-500."),
    ValidationRule("daily_customers", 10.0, 100000.0,
                   "Daily customer flow should reflect the trade area's passing traffic."),
    ValidationRule("conversion_rate", 0.01, 0.9,
                   "Conversion rate is a fraction between 0 and 1 (e.g., 0.25 for 25%)."),
    ValidationRule("ingredient_cost_ratio", 0.05, 0.7,
                   "Ingredient cost ratio is a fraction of item price (benchmark ~0.32)."),
    ValidationRule("packaging_cost_ratio", 0.0, 0.2,
                   "Packaging cost ratio is a fraction of item price (benchmark ~0.05)."),
    ValidationRule("monthly_rent", 0.0, 500000.0,
                   "Monthly rent outside typical store rent range."),
    ValidationRule("monthly_labor_cost", 0.0, 1000000.0,
                   "Monthly labor cost outside typical store staffing range."),
    ValidationRule("monthly_marketing_cost", 0.0, 300000.0,
                   "Monthly marketing cost outside typical range."),
    ValidationRule("commission_rate", 0.0, 0.4,
                   "Commission rate is a fraction of revenue (typical 0.05-0.25)."),
    ValidationRule("platform_fee_rate", 0.0, 0.3,
                   "Platform fee rate is a fraction of revenue (typical 0.0-0.1)."),
    ValidationRule("initial_investment", 0.0, 10000000.0,
                   "Initial investment outside typical store fit-out range."),
    ValidationRule("latitude", -90.0, 90.0, "Latitude must be between -90 and 90."),
    ValidationRule("longitude", -180.0, 180.0, "Longitude must be between -180 and 180."),
    ValidationRule("platform_subsidy_rate", 0.0, 0.5,
                   "Platform subsidy rate is a fraction of item price (default 0.05)."),
    ValidationRule("price_elasticity_coefficient", 0.0, 5.0,
                   "Price elasticity coefficient should be between 0 and 5 (default 1.5)."),
    ValidationRule("category_influence_factor", 0.5, 2.0,
                   "Category influence factor should be between 0.5 and 2.0 (default 1.0)."),
)

RULE_BY_NAME: Dict[str, ValidationRule] = {rule.parameter_name: rule for rule in VALIDATION_RULES}
INVALID_NAME_CHARACTERS = '\\/:*?"<>|'
CATEGORY_SUM_TOLERANCE = 0.02


def check_value(parameter_name: str, value: object) -> Optional[str]:
    """Return an error message if the value is outside its allowed range, else None."""
    rule = RULE_BY_NAME.get(parameter_name)
    if rule is None:
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return f"{parameter_name} must be a number."
    if math.isnan(number) or number < rule.min_value or number > rule.max_value:
        return (
            f"{parameter_name}={number:g} is outside the allowed range "
            f"[{rule.min_value:g}, {rule.max_value:g}]. {rule.consistency_message}"
        ).strip()
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project. Returns (errors, warnings)."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")
    elif any(ch in INVALID_NAME_CHARACTERS for ch in project.name):
        errors.append(
            f"Project name must not contain any of these characters: {INVALID_NAME_CHARACTERS}"
        )

    for field_name in ("city", "area", "business_circle_type"):
        if not getattr(project, field_name):
            errors.append(f"{field_name} must not be empty.")

    for field_name in NUMERIC_FIELDS:
        message = check_value(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    for field_name in ("platform_subsidy_rate", "price_elasticity_coefficient",
                       "category_influence_factor"):
        message = check_value(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        for category_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{category_name}' proportion {ratio:g} must be within [0, 1].")
        total = sum(project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            errors.append(
                f"Category proportions sum to {total:.3f}; they must sum to 1.00."
            )

    variable_ratio_total = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio_total >= 0.9:
        errors.append(
            "Variable cost ratios (ingredient, packaging, commission, platform fee) "
            "leave almost no margin; revise the inputs."
        )
    elif variable_ratio_total >= 0.7:
        warnings.append(
            "Variable cost ratios are very high; the store may struggle to reach profitability."
        )

    if project.ingredient_cost_ratio > 0.40:
        warnings.append("Ingredient cost ratio is above 40%, well above the industry benchmark.")
    if project.conversion_rate > 0.5:
        warnings.append("Conversion rate above 50% is unusually optimistic; check the input.")
    if project.platform_subsidy_rate > 0.2:
        warnings.append("Platform subsidy above 20% may not be sustainable.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if project.monthly_rent + project.monthly_labor_cost == 0:
        warnings.append("Rent and labor costs are both zero; verify the fixed cost inputs.")

    return errors, warnings
