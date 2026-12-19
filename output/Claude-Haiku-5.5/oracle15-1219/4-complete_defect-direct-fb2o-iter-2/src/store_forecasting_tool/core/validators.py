"""Parameter validation: range checks, logical consistency and benchmarks."""
from __future__ import annotations

from typing import Dict, List, Tuple

from .project_models import Project

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 1000.0),
    "daily_customers": (1.0, 100000.0),
    "conversion_rate": (0.01, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10000000.0),
    "monthly_labor_cost": (0.0, 10000000.0),
    "monthly_marketing_cost": (0.0, 10000000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100000000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

# Industry-standard benchmark ranges (used for hints, not hard errors).
BENCHMARKS: Dict[str, Tuple[float, float]] = {
    "conversion_rate": (0.20, 0.60),
    "ingredient_cost_ratio": (0.28, 0.38),
    "packaging_cost_ratio": (0.03, 0.08),
    "commission_rate": (0.10, 0.25),
    "platform_fee_rate": (0.02, 0.10),
}

CHINA_LONGITUDE_RANGE = (73.0, 135.5)
CHINA_LATITUDE_RANGE = (3.5, 53.6)
CATEGORY_SUM_TOLERANCE = 0.01
VARIABLE_COST_WARNING_RATIO = 0.90
HIGH_CONVERSION_WARNING = 0.80


def check_ranges(project: Project) -> List[str]:
    """Return hard errors for values outside their allowed ranges."""
    errors: List[str] = []
    if not str(project.name).strip():
        errors.append("Store name must not be empty.")
    if not project.categories:
        errors.append("At least one category is required.")
    for field_name, (low, high) in RANGES.items():
        value = getattr(project, field_name)
        try:
            ok = low <= float(value) <= high
        except (TypeError, ValueError):
            ok = False
        if not ok:
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}].")
    for name, ratio in project.categories.items():
        try:
            ok = 0.0 <= float(ratio) <= 1.0
        except (TypeError, ValueError):
            ok = False
        if not ok:
            errors.append(f"Category '{name}' ratio {ratio} must be within [0, 1].")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical-consistency warnings."""
    warnings: List[str] = []
    total_ratio = sum(float(v) for v in project.categories.values())
    if abs(total_ratio - 1.0) > CATEGORY_SUM_TOLERANCE:
        warnings.append(
            f"Category ratios sum to {total_ratio:.2f}; they will be normalized to 1.00."
        )
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= VARIABLE_COST_WARNING_RATIO:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of price, leaving very little margin."
        )
    if not (CHINA_LONGITUDE_RANGE[0] <= project.longitude <= CHINA_LONGITUDE_RANGE[1]
            and CHINA_LATITUDE_RANGE[0] <= project.latitude <= CHINA_LATITUDE_RANGE[1]):
        warnings.append("Coordinates lie outside mainland China; please verify longitude/latitude.")
    if project.conversion_rate >= HIGH_CONVERSION_WARNING:
        warnings.append(
            f"Order conversion rate {project.conversion_rate:.0%} is unusually high."
        )
    if project.platform_subsidy_rate > 0.2 and project.price_elasticity > 3.0:
        warnings.append("High subsidy combined with high elasticity may overstate order growth.")
    return warnings


def benchmark_hints(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmarks."""
    hints: List[str] = []
    for field_name, (low, high) in BENCHMARKS.items():
        value = float(getattr(project, field_name))
        if value < low:
            hints.append(
                f"{field_name}={value:.2%} is below the industry benchmark [{low:.0%}, {high:.0%}]."
            )
        elif value > high:
            hints.append(
                f"{field_name}={value:.2%} is above the industry benchmark [{low:.0%}, {high:.0%}]."
            )
    return hints


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Validate a project.

    Returns ``(errors, warnings)``. Warnings include consistency prompts and
    benchmark hints. Errors mean the parameters must be corrected.
    """
    errors = check_ranges(project)
    warnings = check_consistency(project) + benchmark_hints(project)
    return errors, warnings
