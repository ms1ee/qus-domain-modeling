"""Input validation: range checks, logical consistency prompts and category normalization."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

RANGE_RULES = {
    "longitude": (-180.0, 180.0, "Longitude"),
    "latitude": (-90.0, 90.0, "Latitude"),
    "avg_item_price": (1.0, 1000.0, "Average item price"),
    "daily_customers": (0.0, 100000.0, "Daily passing customers"),
    "conversion_rate": (0.0, 1.0, "In-store conversion rate"),
    "ingredient_cost_ratio": (0.05, 0.80, "Ingredient cost ratio"),
    "packaging_cost_ratio": (0.0, 0.30, "Packaging cost ratio"),
    "monthly_rent": (0.0, 5000000.0, "Monthly rent"),
    "monthly_labor_cost": (0.0, 5000000.0, "Monthly core labor cost"),
    "monthly_marketing_cost": (0.0, 5000000.0, "Monthly marketing cost"),
    "commission_rate": (0.0, 0.40, "Platform commission rate"),
    "platform_fee_rate": (0.0, 0.20, "Platform delivery fee rate"),
    "initial_investment": (0.0, 100000000.0, "Initial investment"),
    "platform_subsidy_rate": (0.0, 0.50, "Platform subsidy rate"),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient"),
    "category_influence_factor": (0.5, 1.5, "Category influence factor"),
}


def check_field_value(field: str, value: float) -> Optional[str]:
    """Return an error message when ``value`` is outside the allowed range, else None."""
    if field not in RANGE_RULES:
        return None
    lower, upper, label = RANGE_RULES[field]
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{label} must be a number."
    if not math.isfinite(number):
        return f"{label} must be a finite number."
    if number < lower or number > upper:
        return f"{label} must be between {lower:g} and {upper:g} (got {number:g})."
    return None


def normalize_category_ratios(categories: Dict[str, float]) -> Dict[str, float]:
    """Clean category names, convert percentages and normalize proportions to sum to 1."""
    cleaned: Dict[str, float] = {}
    for name, ratio in categories.items():
        key = str(name).strip()
        if not key:
            continue
        value = float(ratio)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"Invalid proportion for category '{key}': {ratio}")
        cleaned[key] = cleaned.get(key, 0.0) + value
    total = sum(cleaned.values())
    if total <= 0:
        raise ValueError("Category proportions must sum to a positive value.")
    if total > 1.5:  # interpreted as percentages
        cleaned = {key: value / 100.0 for key, value in cleaned.items()}
        total = sum(cleaned.values())
    return {key: value / total for key, value in cleaned.items()}


def parse_category_spec(text: str) -> Dict[str, float]:
    """Parse a text such as ``'main meal:0.6, drink:0.2, snack:0.2'``."""
    parsed: Dict[str, float] = {}
    tokens = [token for token in text.replace(";", ",").replace("|", ",").split(",")]
    for token in tokens:
        token = token.strip()
        if not token:
            continue
        if ":" in token:
            name, value_text = token.split(":", 1)
        elif "=" in token:
            name, value_text = token.split("=", 1)
        else:
            raise ValueError(f"Cannot parse category entry '{token}', use 'name:ratio'.")
        try:
            value = float(value_text.strip().rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"Invalid ratio in '{token}'.") from exc
        parsed[name.strip()] = parsed.get(name.strip(), 0.0) + value
    if not parsed:
        raise ValueError("No category proportions were given.")
    return normalize_category_ratios(parsed)


def validate_project(project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Errors are violations of range or basic rules;
    warnings are logical-consistency prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name must not be empty.")

    for field, (_, _, _) in RANGE_RULES.items():
        message = check_field_value(field, getattr(project, field))
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        if any(value < 0 for value in project.categories.values()):
            errors.append("Category proportions must not be negative.")
        total = sum(project.categories.values())
        if total <= 0:
            errors.append("Category proportions must sum to a positive value.")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"Category proportions sum to {total:.2f}; they will be normalized to 1.00."
            )

    variable_share = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_share >= 0.95:
        errors.append(
            f"Variable cost ratios total {variable_share:.0%}, which leaves no contribution margin."
        )
    elif variable_share > 0.70:
        warnings.append(
            f"Variable cost ratios total {variable_share:.0%}; margins will be very thin."
        )

    if project.ingredient_cost_ratio + project.packaging_cost_ratio > 0.50:
        warnings.append("Ingredient and packaging costs exceed 50% of item price.")
    if project.commission_rate + project.platform_fee_rate > 0.25:
        warnings.append("Platform commission and delivery fees are unusually high (>25%).")
    if project.platform_subsidy_rate > 0.20:
        warnings.append("A platform subsidy above 20% may erode customer unit price significantly.")
    if project.conversion_rate > 0.60:
        warnings.append("In-store conversion above 60% is unusually high; please verify.")
    if project.daily_customers == 0:
        warnings.append("Daily passing customers is zero; order volume will be zero.")
    if project.initial_investment == 0:
        warnings.append("No initial investment recorded; payback period will be zero.")
    if project.monthly_rent + project.monthly_labor_cost > 0 and project.avg_item_price > 0:
        fixed_per_day = (project.monthly_rent + project.monthly_labor_cost) / 30.0
        if fixed_per_day > project.avg_item_price * project.daily_customers:
            warnings.append(
                "Rent and labor exceed the rough daily revenue ceiling from passing customers."
            )

    return errors, warnings
