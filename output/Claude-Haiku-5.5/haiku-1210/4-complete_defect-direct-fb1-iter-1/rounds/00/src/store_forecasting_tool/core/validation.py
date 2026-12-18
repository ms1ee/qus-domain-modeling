"""Input validation: range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from .project_models import Project

RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (1.0, 2000.0),
    "daily_customers": (0.0, 100000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 1.0),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 1.0),
    "platform_fee_rate": (0.0, 1.0),
    "initial_investment": (0.0, 100_000_000.0),
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 10.0),
    "category_influence_factor": (0.0, 5.0),
}

# (low, high, description) benchmark ranges for critical metrics.
BENCHMARKS: Dict[str, Tuple[float, float, str]] = {
    "conversion_rate": (0.05, 0.30, "in-store conversion of exposed traffic"),
    "ingredient_cost_ratio": (0.25, 0.40, "ingredient cost as a share of sales"),
    "packaging_cost_ratio": (0.02, 0.08, "packaging cost as a share of sales"),
    "commission_rate": (0.00, 0.08, "commission as a share of sales"),
    "platform_fee_rate": (0.10, 0.25, "delivery platform fee as a share of sales"),
    "platform_subsidy_rate": (0.00, 0.10, "platform subsidy rate"),
}

CATEGORY_SUM_TOLERANCE = 0.01


def check_ranges(project: Project) -> List[str]:
    """Return error messages for numeric fields outside their allowed range."""
    errors: List[str] = []
    for field_name, (low, high) in RANGES.items():
        value = getattr(project, field_name)
        if not isinstance(value, (int, float)) or math.isnan(value):
            errors.append(f"{field_name} must be a number")
            continue
        if not low <= value <= high:
            errors.append(f"{field_name}={value} is outside the allowed range [{low}, {high}]")
    return errors


def check_categories(categories: Dict[str, float]) -> List[str]:
    """Validate category composition: names present, ratios in [0, 1], sum to 1."""
    if not categories:
        return ["at least one category is required"]
    errors: List[str] = []
    for name, ratio in categories.items():
        if not name:
            errors.append("category name must not be empty")
        if not 0.0 <= ratio <= 1.0:
            errors.append(f"category '{name}' ratio {ratio} must be between 0 and 1")
    total = sum(categories.values())
    if abs(total - 1.0) > CATEGORY_SUM_TOLERANCE:
        errors.append(f"category ratios sum to {total:.4f}, expected 1.0 (100%)")
    return errors


def check_consistency(project: Project) -> List[str]:
    """Return logical consistency errors between related parameters."""
    errors: List[str] = []
    variable_ratio = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if variable_ratio >= 1.0:
        errors.append(
            "ingredient, packaging, commission and platform fee ratios add up to "
            f"{variable_ratio:.1%} of sales, so every order would lose money"
        )
    return errors


def consistency_prompts(project: Project) -> List[str]:
    """Return soft logical warnings that the user may confirm."""
    prompts: List[str] = []
    if project.platform_subsidy_rate > 0.15:
        prompts.append("platform subsidy rate above 15% is unusually high")
    if project.conversion_rate == 0:
        prompts.append("conversion rate is 0, so no orders will be forecast")
    if project.initial_investment == 0:
        prompts.append("initial investment is 0; payback period will be reported as 0 months")
    if project.price_elasticity == 0:
        prompts.append("price elasticity is 0, so subsidies will not change order volume")
    if project.monthly_rent + project.monthly_labor_cost > 0 and project.avg_item_price < 10:
        prompts.append("average item price is very low relative to fixed costs")
    return prompts


def benchmark_warnings(project: Project) -> List[str]:
    """Compare critical metrics with industry benchmark ranges."""
    warnings: List[str] = []
    for field_name, (low, high, description) in BENCHMARKS.items():
        value = getattr(project, field_name)
        if value < low:
            warnings.append(
                f"{field_name}={value:.2%} is below the typical benchmark "
                f"({low:.0%}-{high:.0%}) for {description}"
            )
        elif value > high:
            warnings.append(
                f"{field_name}={value:.2%} is above the typical benchmark "
                f"({low:.0%}-{high:.0%}) for {description}"
            )
    return warnings


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Run all checks. Returns (errors, warnings)."""
    errors = check_ranges(project) + check_categories(project.categories) + check_consistency(project)
    warnings = benchmark_warnings(project) + consistency_prompts(project)
    return errors, warnings


def parse_category_text(text: str) -> Dict[str, float]:
    """Parse text such as 'main_meal:0.6, snack:20%, drink:20' into a category dict.

    If the ratios sum to roughly 100 they are divided by 100 automatically.
    """
    result: Dict[str, float] = {}
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"'{part}' must be written as name:ratio")
        name, raw = part.split(":", 1)
        name = name.strip()
        raw = raw.strip()
        if not name:
            raise ValueError("category name must not be empty")
        is_percent = raw.endswith("%")
        try:
            value = float(raw.rstrip("%"))
        except ValueError as exc:
            raise ValueError(f"ratio '{raw}' for category '{name}' is not a number") from exc
        if is_percent:
            value /= 100.0
        result[name] = value
    if result and sum(result.values()) > 1.5:
        result = {k: v / 100.0 for k, v in result.items()}
    return result
