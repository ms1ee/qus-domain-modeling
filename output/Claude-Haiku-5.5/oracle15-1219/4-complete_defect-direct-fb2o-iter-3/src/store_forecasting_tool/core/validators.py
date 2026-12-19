"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from ..analysis.prediction_engine import LOCATION_FACTORS, normalize_key
from .project_models import Project

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 10000.0),
    "daily_customers": (0.0, 1000000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 1e8),
    "monthly_labor_cost": (0.0, 1e8),
    "monthly_marketing_cost": (0.0, 1e8),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 1e10),
}

# Industry benchmark ranges for critical metrics (warnings only).
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.02, 0.06),
    "commission_rate": (0.00, 0.20),
    "platform_fee_rate": (0.00, 0.20),
    "conversion_rate": (0.20, 0.80),
}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns (errors, warnings). A project with errors must not be used.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("name must not be empty")
    for label in ("city", "area", "business_circle_type"):
        if not str(getattr(project, label)).strip():
            errors.append(f"{label} must not be empty")

    numeric: Dict[str, float] = {}
    for field_name, (low, high) in RANGES.items():
        value = getattr(project, field_name)
        if not _is_number(value):
            errors.append(f"{field_name} must be a finite number")
            continue
        if not (low <= value <= high):
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}]")
        else:
            numeric[field_name] = float(value)

    categories = project.categories or {}
    if not categories:
        errors.append("at least one category is required")
    else:
        bad = [name for name, ratio in categories.items() if not _is_number(ratio) or ratio < 0 or ratio > 1]
        if bad:
            errors.append(f"category ratios must be within [0, 1]: {', '.join(bad)}")
        else:
            total = sum(categories.values())
            if abs(total - 1.0) > 0.02:
                warnings.append(f"category ratios sum to {total:.1%}, expected 100%")

    cost_keys = ("ingredient_cost_ratio", "packaging_cost_ratio", "commission_rate", "platform_fee_rate")
    if all(k in numeric for k in cost_keys):
        variable_ratio = sum(numeric[k] for k in cost_keys)
        if variable_ratio >= 1.0:
            errors.append(
                f"variable cost ratios sum to {variable_ratio:.0%}, leaving no contribution margin"
            )

    for field_name, (low, high) in BENCHMARKS.items():
        if field_name in numeric and not (low <= numeric[field_name] <= high):
            warnings.append(
                f"{field_name}={numeric[field_name]:.1%} is outside the industry benchmark "
                f"{low:.0%}-{high:.0%}"
            )

    if str(project.business_circle_type).strip():
        key = normalize_key(project.business_circle_type)
        if key not in LOCATION_FACTORS:
            warnings.append(
                f"business circle type '{project.business_circle_type}' is not a known type; "
                "a default location factor will be used"
            )

    if "daily_customers" in numeric and "conversion_rate" in numeric:
        if numeric["daily_customers"] > 0 and numeric["conversion_rate"] == 0:
            warnings.append("daily customers are positive but conversion rate is zero; no orders will be forecast")

    if "initial_investment" in numeric and numeric["initial_investment"] == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0")

    if "avg_item_price" in numeric and "monthly_rent" in numeric and "daily_customers" in numeric:
        if numeric["monthly_rent"] > 0 and numeric["daily_customers"] == 0:
            warnings.append("monthly rent is set but there is no customer traffic")

    return errors, warnings
