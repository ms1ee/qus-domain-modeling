"""Input validation: range checks, logical consistency and industry benchmarks."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

BUSINESS_CIRCLE_TYPES: Tuple[str, ...] = (
    "commercial",
    "office",
    "residential",
    "university",
    "tourist",
    "transport hub",
    "community",
    "industrial",
)

# Hard limits: values outside these ranges are rejected.
HARD_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e9),
    "monthly_labor_cost": (0.0, 1e9),
    "monthly_marketing_cost": (0.0, 1e9),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e10),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.0, 5.0),
}

# Industry benchmark ranges: values outside produce warnings only.
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "ingredient_cost_ratio": (0.28, 0.38, "chain restaurant food-cost ratio"),
    "packaging_cost_ratio": (0.02, 0.08, "takeaway packaging share of price"),
    "conversion_rate": (0.20, 0.45, "typical order conversion of store traffic"),
    "commission_rate": (0.03, 0.20, "typical delivery commission range"),
    "platform_fee_rate": (0.02, 0.10, "typical platform service fee"),
    "platform_subsidy_rate": (0.0, 0.10, "typical platform subsidy level"),
}

CATEGORY_SUM_TOLERANCE = 0.01


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def check_categories(categories: Dict[str, float]) -> List[str]:
    """Return error messages for an invalid category composition."""
    errors: List[str] = []
    if not categories:
        return ["At least one category is required."]
    for name, ratio in categories.items():
        if not str(name).strip():
            errors.append("Category names must not be empty.")
        if not _finite(ratio) or not 0.0 <= float(ratio) <= 1.0:
            errors.append(f"Category '{name}' ratio must be between 0 and 1.")
    total = sum(float(v) for v in categories.values() if _finite(v))
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        errors.append(f"Category ratios must sum to 1.0 (current sum {total:.3f}).")
    return errors


def validate_project(project: Any) -> List[str]:
    """Validate a project.

    Raises ValueError listing all hard errors. Returns a list of warnings
    (logical consistency prompts and benchmark deviations).
    """
    errors: List[str] = []
    warnings: List[str] = []

    name = project.name.strip() if isinstance(project.name, str) else ""
    if not name:
        errors.append("Project name must not be empty.")
    if any(ch in name for ch in '\\/:*?"<>|'):
        errors.append('Project name must not contain any of \\ / : * ? " < > |.')

    for label in ("city", "area", "business_circle_type"):
        if not str(getattr(project, label)).strip():
            errors.append(f"'{label}' must not be empty.")

    if str(project.business_circle_type).strip().lower() not in BUSINESS_CIRCLE_TYPES:
        warnings.append(
            "Business district type is not a standard type ("
            + ", ".join(BUSINESS_CIRCLE_TYPES)
            + ")."
        )

    for field, (low, high) in HARD_RANGES.items():
        value = getattr(project, field)
        if not _finite(value) or not low <= float(value) <= high:
            errors.append(f"'{field}' must be between {low} and {high} (got {value}).")

    errors.extend(check_categories(project.categories))

    cost_sum = (
        float(project.ingredient_cost_ratio)
        + float(project.packaging_cost_ratio)
        + float(project.commission_rate)
        + float(project.platform_fee_rate)
    )
    if cost_sum >= 1.0:
        errors.append(
            "Variable cost ratios (ingredient + packaging + commission + platform fee) "
            "must total less than 100% of the unit price."
        )
    elif cost_sum >= 0.85:
        warnings.append(
            f"Variable cost ratios total {cost_sum:.0%} of the unit price, "
            "leaving very little contribution margin."
        )

    for field, (low, high, note) in BENCHMARKS.items():
        value = getattr(project, field)
        if not _finite(value) or not low <= float(value) <= high:
            warnings.append(
                f"'{field}' = {value} is outside the industry benchmark "
                f"{low}-{high} ({note})."
            )

    if _finite(project.daily_customers) and float(project.daily_customers) == 0:
        warnings.append("Daily customers is 0; no orders can be forecast.")

    if (
        _finite(project.avg_item_price)
        and _finite(project.daily_customers)
        and _finite(project.conversion_rate)
    ):
        revenue_ceiling = (
            float(project.avg_item_price)
            * float(project.daily_customers)
            * 30.0
            * float(project.conversion_rate)
        )
        fixed = (
            float(project.monthly_rent)
            + float(project.monthly_labor_cost)
            + float(project.monthly_marketing_cost)
        )
        if fixed > revenue_ceiling > 0:
            warnings.append(
                "Monthly rent, labor and marketing exceed the rough revenue ceiling "
                "implied by traffic, conversion and price; check the inputs."
            )

    if _finite(project.initial_investment) and float(project.initial_investment) == 0:
        warnings.append("Initial investment is 0; payback period will be reported as 0.")

    if errors:
        raise ValueError("\n".join(errors))
    return warnings
