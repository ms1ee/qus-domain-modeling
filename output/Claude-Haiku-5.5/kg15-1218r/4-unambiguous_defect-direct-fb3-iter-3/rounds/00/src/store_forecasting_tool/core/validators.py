"""Range checks, logical consistency prompts and industry benchmark checks."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

from ..analysis.model_config import BUSINESS_CIRCLE_EXPOSURE_FACTORS
from .project_models import Project, TEXT_FIELDS

# Hard validation ranges for numeric parameters.
PARAMETER_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (0.0, 20000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.05, 0.80),
    "packaging_cost_ratio": (0.0, 0.20),
    "monthly_rent": (0.0, 500000.0),
    "monthly_labor_cost": (0.0, 1000000.0),
    "monthly_marketing_cost": (0.0, 500000.0),
    "commission_rate": (0.0, 0.30),
    "platform_fee_rate": (0.0, 0.30),
    "initial_investment": (0.0, 100000000.0),
}

# Industry benchmark ranges (advisory only).
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.36),
    "packaging_cost_ratio": (0.02, 0.05),
    "commission_rate": (0.0, 0.18),
    "platform_fee_rate": (0.0, 0.06),
    "gross_margin": (0.55, 0.72),
    "labor_ratio": (0.15, 0.25),
    "rent_ratio": (0.05, 0.12),
    "marketing_ratio": (0.02, 0.06),
    "net_margin": (0.08, 0.20),
    "payback_months": (6.0, 24.0),
    "safety_margin": (0.20, 1.00),
}

CATEGORY_SUM_TOLERANCE = 0.01
MAX_VARIABLE_COST_RATIO = 0.80


def validate_value(attribute: str, value) -> Optional[str]:
    """Validate one parameter. Returns an error message or None."""
    if attribute in PARAMETER_RANGES:
        low, high = PARAMETER_RANGES[attribute]
        try:
            number = float(value)
        except (TypeError, ValueError):
            return f"{attribute} must be a number"
        if math.isnan(number) or not (low <= number <= high):
            return f"{attribute} must be between {low:g} and {high:g} (got {value})"
        return None
    if attribute in TEXT_FIELDS:
        if not str(value).strip():
            return f"{attribute} cannot be empty"
        return None
    if attribute == "categories":
        return _categories_error(value)
    return None


def _categories_error(categories) -> Optional[str]:
    if not isinstance(categories, dict) or not categories:
        return "at least one category is required"
    for name, ratio in categories.items():
        if not str(name).strip():
            return "category names cannot be empty"
        try:
            number = float(ratio)
        except (TypeError, ValueError):
            return f"category '{name}' ratio must be a number"
        if math.isnan(number) or not (0.0 <= number <= 1.0):
            return f"category '{name}' ratio must be between 0 and 1 (got {ratio})"
    return None


def validate_project(project: Project) -> List[str]:
    """Return hard validation errors (empty list means valid)."""
    errors: List[str] = []
    for attribute in TEXT_FIELDS:
        error = validate_value(attribute, getattr(project, attribute))
        if error:
            errors.append(error)
    for attribute in PARAMETER_RANGES:
        error = validate_value(attribute, getattr(project, attribute))
        if error:
            errors.append(error)
    error = validate_value("categories", project.categories)
    if error:
        errors.append(error)
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency prompts (warnings)."""
    warnings: List[str] = []
    if isinstance(project.categories, dict) and project.categories:
        total = sum(float(v) for v in project.categories.values())
        if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
            warnings.append(
                f"Category proportions sum to {total:.2f}; expected 1.00 "
                "(they will be normalised in the forecast)."
            )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= MAX_VARIABLE_COST_RATIO:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; "
            "the store has very little contribution margin."
        )
    if project.daily_customers * project.conversion_rate < 1:
        warnings.append("Expected daily orders are below 1; check traffic and conversion inputs.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be reported as immediate.")
    if project.longitude == 0 and project.latitude == 0:
        warnings.append("Coordinates are exactly (0, 0); please verify the location.")
    if str(project.business_circle_type).strip().lower().replace(" ", "_") not in BUSINESS_CIRCLE_EXPOSURE_FACTORS:
        warnings.append(
            "Unknown business district type; a neutral exposure factor (1.0) will be used. "
            f"Known types: {', '.join(BUSINESS_CIRCLE_EXPOSURE_FACTORS)}."
        )
    return warnings


def check_benchmarks(project: Project) -> List[str]:
    """Compare critical cost ratios with industry benchmarks."""
    notes: List[str] = []
    checks = (
        ("ingredient_cost_ratio", project.ingredient_cost_ratio, "Ingredient cost ratio"),
        ("packaging_cost_ratio", project.packaging_cost_ratio, "Packaging cost ratio"),
        ("commission_rate", project.commission_rate, "Commission rate"),
        ("platform_fee_rate", project.platform_fee_rate, "Platform fee rate"),
    )
    for key, value, label in checks:
        low, high = BENCHMARKS[key]
        if value > high:
            notes.append(f"{label} {value:.1%} is above the industry benchmark ({high:.1%}).")
        elif value < low:
            notes.append(
                f"{label} {value:.1%} is below the typical range ({low:.1%}); "
                "check whether costs are under-estimated."
            )
    return notes


def collect_prompts(project: Project) -> List[str]:
    """All non-blocking prompts (consistency and benchmark notes)."""
    return check_consistency(project) + check_benchmarks(project)


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse ``"Main:0.5,Drink:0.3,Dessert:20%"`` into a dict of ratios."""
    result: Dict[str, float] = {}
    raw_items = [item for item in str(text).replace(";", ",").split(",") if item.strip()]
    if not raw_items:
        raise ValueError("no categories given")
    for item in raw_items:
        if ":" not in item:
            raise ValueError(f"'{item.strip()}' must look like 'Name:ratio'")
        name, ratio_text = item.split(":", 1)
        name = name.strip()
        if not name:
            raise ValueError("category name cannot be empty")
        ratio_text = ratio_text.strip()
        try:
            if ratio_text.endswith("%"):
                ratio = float(ratio_text[:-1]) / 100.0
            else:
                ratio = float(ratio_text)
        except ValueError as exc:
            raise ValueError(f"invalid ratio '{ratio_text}' for '{name}'") from exc
        result[name] = ratio
    return result
