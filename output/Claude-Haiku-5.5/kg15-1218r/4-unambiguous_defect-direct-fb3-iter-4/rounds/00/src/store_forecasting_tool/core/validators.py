"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from typing import Dict, List, Mapping, Tuple

from .project_models import Project

FORBIDDEN_NAME_CHARS = '\\/:*?"<>|'

# Hard limits: values outside these ranges are rejected.
RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (0.0, 200000.0),
    "conversion_rate": (0.001, 1.0),
    "ingredient_cost_ratio": (0.0, 0.9),
    "packaging_cost_ratio": (0.0, 0.3),
    "monthly_rent": (0.0, 5_000_000.0),
    "monthly_labor_cost": (0.0, 5_000_000.0),
    "monthly_marketing_cost": (0.0, 5_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 50_000_000.0),
}

# Industry benchmark ranges: values outside produce warnings only.
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.15, 0.45, "in-store conversion of exposed traffic"),
    "ingredient_cost_ratio": (0.28, 0.35, "food cost typically 28%-35% of price"),
    "packaging_cost_ratio": (0.03, 0.06, "packaging typically 3%-6% of price"),
    "commission_rate": (0.05, 0.20, "platform commission typically 5%-20%"),
    "platform_fee_rate": (0.00, 0.06, "delivery/platform service fee typically 0%-6%"),
}


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns a tuple ``(errors, warnings)``. Errors must be fixed before
    analysis; warnings are logical-consistency or benchmark prompts.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not project.name.strip():
        errors.append("name must not be empty")
    elif any(ch in project.name for ch in FORBIDDEN_NAME_CHARS):
        errors.append(f"name must not contain any of: {FORBIDDEN_NAME_CHARS}")
    if not project.city.strip():
        errors.append("city must not be empty")
    if not project.area.strip():
        errors.append("area (region) must not be empty")
    if not project.business_circle_type.strip():
        errors.append("business_circle_type must not be empty")

    for field_name, (low, high) in RANGE_RULES.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            errors.append(f"{field_name} must be within [{low}, {high}] (got {value})")

    if not project.categories:
        errors.append("at least one category is required")
    else:
        if any(float(v) < 0 for v in project.categories.values()):
            errors.append("category ratios must not be negative")
        total = sum(max(float(v), 0.0) for v in project.categories.values())
        if total <= 0:
            errors.append("category ratios must sum to a positive value")
        elif abs(total - 1.0) > 0.01:
            warnings.append(
                f"category ratios sum to {total:.2%}; they will be normalised to 100%"
            )

    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"variable cost ratios total {variable_ratio:.1%}, which reaches or exceeds 100% of price"
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"variable cost ratios total {variable_ratio:.1%}; little contribution margin remains"
        )

    for field_name, (low, high, label) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if not (low <= value <= high):
            warnings.append(
                f"{field_name} = {value:.2%} is outside the benchmark {low:.0%}-{high:.0%} ({label})"
            )

    if project.initial_investment == 0:
        warnings.append("initial_investment is zero; payback period will be 0 months")
    if project.daily_customers == 0:
        warnings.append("daily_customers is zero; the forecast will predict no orders")
    if project.conversion_rate > 0.6:
        warnings.append("conversion_rate above 60% is unusually high")

    return errors, warnings


def normalize_categories(categories: Mapping[str, float]) -> Dict[str, float]:
    """Scale category ratios so that they sum to 1."""
    cleaned = {str(k).strip(): max(float(v), 0.0) for k, v in categories.items() if str(k).strip()}
    if not cleaned:
        return {}
    total = sum(cleaned.values())
    if total <= 0:
        share = 1.0 / len(cleaned)
        return {k: share for k in cleaned}
    return {k: v / total for k, v in cleaned.items()}
