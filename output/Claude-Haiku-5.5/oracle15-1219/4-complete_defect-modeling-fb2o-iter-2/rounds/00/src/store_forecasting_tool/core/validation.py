"""Input validation: range checks, consistency prompts and naming rules."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .project_models import Project

INVALID_NAME_CHARS = set('\\/:*?"<>|')


@dataclass(frozen=True)
class ValidationRule:
    """Hard range plus a typical (benchmark-like) band for one parameter."""

    parameter_name: str
    min_value: float
    max_value: float
    typical_min: Optional[float] = None
    typical_max: Optional[float] = None
    consistency_prompt: str = ""


VALIDATION_RULES: tuple[ValidationRule, ...] = (
    ValidationRule("longitude", -180.0, 180.0),
    ValidationRule("latitude", -90.0, 90.0),
    ValidationRule(
        "avg_item_price", 0.5, 2000.0, 10.0, 200.0,
        "Average item price is unusual for a chain restaurant; please confirm.",
    ),
    ValidationRule(
        "daily_customers", 0.0, 50000.0, 50.0, 3000.0,
        "Daily customer traffic is outside the typical store range.",
    ),
    ValidationRule(
        "conversion_rate", 0.0, 1.0, 0.05, 0.9,
        "Order conversion rate is unusually low or high.",
    ),
    ValidationRule(
        "ingredient_cost_ratio", 0.0, 0.8, 0.20, 0.45,
        "Ingredient cost ratio is outside the typical restaurant range (20%-45%).",
    ),
    ValidationRule(
        "packaging_cost_ratio", 0.0, 0.3, 0.01, 0.10,
        "Packaging cost ratio is outside the typical range (1%-10%).",
    ),
    ValidationRule(
        "monthly_rent", 0.0, 2_000_000.0, 5000.0, 200000.0,
        "Monthly rent is outside the typical range for a single store.",
    ),
    ValidationRule(
        "monthly_labor_cost", 0.0, 2_000_000.0, 10000.0, 300000.0,
        "Monthly labor cost is outside the typical range for a single store.",
    ),
    ValidationRule(
        "monthly_marketing_cost", 0.0, 1_000_000.0, 0.0, 100000.0,
        "Monthly marketing cost is unusually high.",
    ),
    ValidationRule(
        "commission_rate", 0.0, 0.5, 0.0, 0.30,
        "Commission rate is unusually high for delivery platforms.",
    ),
    ValidationRule(
        "platform_fee_rate", 0.0, 0.4, 0.0, 0.25,
        "Platform fee rate is unusually high.",
    ),
    ValidationRule(
        "initial_investment", 0.0, 50_000_000.0, 100000.0, 5_000_000.0,
        "Initial investment is outside the typical range for a single store.",
    ),
)


def is_safe_project_name(name: str) -> bool:
    """Return True when a project name can safely be used as a file name."""
    if not name or name.strip() != name or len(name) > 100:
        return False
    if name in (".", ".."):
        return False
    return not any(char in INVALID_NAME_CHARS for char in name)


def validate_project(project: Project) -> tuple[list[str], list[str]]:
    """Validate a project.

    Returns:
        (errors, warnings). Errors make the project unusable; warnings are
        consistency prompts that the user should review.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not is_safe_project_name(project.name):
        errors.append(
            "Project name must be non-empty and must not contain "
            "any of these characters: \\ / : * ? \" < > |"
        )
    if not project.city:
        errors.append("City is required.")
    if not project.area:
        warnings.append("Region (area) is empty.")
    if not project.business_circle_type:
        warnings.append("Business district type is empty; a default location factor will be used.")

    for rule in VALIDATION_RULES:
        value = getattr(project, rule.parameter_name)
        if not math.isfinite(value):
            errors.append(f"{rule.parameter_name} must be a finite number.")
            continue
        if value < rule.min_value or value > rule.max_value:
            errors.append(
                f"{rule.parameter_name}={value:g} is outside the allowed range "
                f"[{rule.min_value:g}, {rule.max_value:g}]."
            )
            continue
        if rule.typical_min is not None and rule.typical_max is not None:
            if value < rule.typical_min or value > rule.typical_max:
                warnings.append(
                    f"{rule.consistency_prompt} (value {value:g}, typical "
                    f"{rule.typical_min:g}-{rule.typical_max:g})"
                )

    # Categories
    if not project.categories:
        errors.append("At least one product category is required.")
    else:
        if any(value < 0 for value in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(max(value, 0.0) for value in project.categories.values())
        if total <= 0:
            errors.append("Category proportions must sum to a positive number.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalised to 1."
            )

    # Logical consistency
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, which "
            "exceeds 100%; the store can never be profitable."
        )
    elif variable_ratio >= 0.9:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, leaving "
            "very little contribution margin."
        )
    if project.daily_customers == 0:
        warnings.append("Daily customer traffic is zero; the order forecast will be zero.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0.")
    if project.latitude == 0 and project.longitude == 0:
        warnings.append("Coordinates are (0, 0); please confirm the physical location.")

    return errors, warnings


def ensure_valid(project: Project) -> list[str]:
    """Raise ValueError when the project has errors; return warnings otherwise."""
    errors, warnings = validate_project(project)
    if errors:
        raise ValueError("; ".join(errors))
    return warnings
