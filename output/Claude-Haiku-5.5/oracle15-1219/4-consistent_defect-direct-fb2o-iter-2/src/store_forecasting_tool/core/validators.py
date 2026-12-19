"""Range checks, logical consistency checks and industry benchmark checks."""
from __future__ import annotations

import math
from typing import Dict, List, Optional

from ..analysis.prediction_engine import BUSINESS_CIRCLE_FACTORS, normalize_key
from .project_models import Project

# Hard range limits for each input parameter.
RANGES: Dict[str, tuple] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (5.0, 500.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 0.9),
    "packaging_cost_ratio": (0.0, 0.3),
    "monthly_rent": (0.0, 1000000.0),
    "monthly_labor_cost": (0.0, 2000000.0),
    "monthly_marketing_cost": (0.0, 1000000.0),
    "commission_rate": (0.0, 0.3),
    "platform_fee_rate": (0.0, 0.3),
    "initial_investment": (0.0, 10000000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.5, 1.5),
}

# Industry-standard benchmark ranges: (low, high, note).
BENCHMARKS: Dict[str, tuple] = {
    "conversion_rate": (0.25, 0.45, "typical in-store conversion of exposed traffic"),
    "ingredient_cost_ratio": (0.28, 0.35, "typical ingredient cost share of price"),
    "packaging_cost_ratio": (0.03, 0.08, "typical packaging cost share of price"),
    "commission_rate": (0.0, 0.20, "typical commission rate"),
    "platform_fee_rate": (0.0, 0.20, "typical delivery platform service fee"),
}


def check_field(field_name: str, value: Optional[float]) -> Optional[str]:
    """Return an error message if the value is outside the allowed range, else None."""
    if field_name not in RANGES:
        return None
    if value is None or not math.isfinite(value):
        return f"{field_name} must be a finite number."
    low, high = RANGES[field_name]
    if value < low or value > high:
        return f"{field_name} must be between {low} and {high}."
    return None


def validate_project(project: Project) -> Dict[str, List[str]]:
    """Run range, consistency and benchmark checks. Returns {'errors': [...], 'warnings': [...]}."""
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name:
        errors.append("Project name is required.")

    for field_name in RANGES:
        message = check_field(field_name, getattr(project, field_name))
        if message:
            errors.append(message)

    if project.categories:
        for cat_name, ratio in project.categories.items():
            if ratio < 0 or ratio > 1:
                errors.append(f"Category '{cat_name}' proportion must be between 0 and 1.")
        total = sum(project.categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"Category proportions sum to {total:.1%}, expected 100%.")
    else:
        warnings.append("No category composition given; a neutral category match (50%) is assumed.")

    for field_name, (low, high, note) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low or value > high:
            warnings.append(
                f"{field_name} = {value} is outside the industry benchmark {low}-{high} ({note})."
            )

    # Logical consistency prompts.
    if project.commission_rate + project.platform_fee_rate > 0.35:
        warnings.append("Combined commission and platform fee above 35% will severely limit margins.")
    if project.ingredient_cost_ratio + project.packaging_cost_ratio > 0.6:
        warnings.append("Product cost above 60% of price leaves gross margin below 40%.")
    if project.conversion_rate > 0 and project.daily_customers == 0:
        warnings.append("Conversion rate is set but daily customers is zero; no orders can be forecast.")
    if project.initial_investment == 0:
        warnings.append("Initial investment is zero; payback period will be zero.")
    if project.business_circle_type and normalize_key(project.business_circle_type) not in BUSINESS_CIRCLE_FACTORS:
        warnings.append("Unrecognized business district type; a neutral location factor (1.0) is applied.")
    if project.subsidy_rate > 0.10:
        warnings.append("A platform subsidy above 10% may erode margins; verify the subsidy budget.")

    return {"errors": errors, "warnings": warnings}
