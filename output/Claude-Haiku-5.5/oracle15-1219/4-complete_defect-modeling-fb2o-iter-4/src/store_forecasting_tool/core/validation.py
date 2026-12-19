"""Input validation, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Mapping, Optional, Tuple

from .project_models import Project


@dataclass(frozen=True)
class Benchmark:
    """An industry-standard reference value for a critical metric."""

    metric_name: str
    benchmark_value: float
    source: str
    higher_is_better: bool = False


BENCHMARKS: Dict[str, Benchmark] = {
    "gross_profit_margin": Benchmark(
        "gross_profit_margin", 0.65,
        "Chain quick-service restaurant industry guideline (approximate)", True,
    ),
    "payback_period_months": Benchmark(
        "payback_period_months", 18.0,
        "Chain restaurant store investment guideline (approximate)",
    ),
    "rent_to_revenue_ratio": Benchmark(
        "rent_to_revenue_ratio", 0.08,
        "Chain restaurant occupancy cost guideline (approximate)",
    ),
    "labor_to_revenue_ratio": Benchmark(
        "labor_to_revenue_ratio", 0.25,
        "Chain restaurant labor cost guideline (approximate)",
    ),
    "ingredient_cost_ratio": Benchmark(
        "ingredient_cost_ratio", 0.35,
        "Chain restaurant food cost guideline (approximate)",
    ),
}

RANGE_RULES: Dict[str, Tuple[float, float]] = {
    "avg_item_price": (1.0, 500.0),
    "daily_customers": (1.0, 20000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 1_000_000.0),
    "monthly_labor_cost": (0.0, 1_000_000.0),
    "monthly_marketing_cost": (0.0, 1_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.5),
    "initial_investment": (0.0, 100_000_000.0),
    "latitude": (-90.0, 90.0),
    "longitude": (-180.0, 180.0),
}


def is_number(value) -> bool:
    """True for finite, non-boolean real numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def check_range(field_name: str, value, low: float, high: float) -> Optional[str]:
    """Return an error message when value is not a number inside [low, high]."""
    if not is_number(value):
        return f"{field_name} must be a finite number."
    if not low <= value <= high:
        return f"{field_name}={value} is outside the allowed range [{low}, {high}]."
    return None


def validate_project(project: Project) -> Tuple[List[str], List[str]]:
    """Run range checks and logical consistency checks.

    Returns (errors, warnings). Errors make the project unusable; warnings are
    prompts for the user to review.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("Project name must not be empty.")

    for field_name, (low, high) in RANGE_RULES.items():
        message = check_range(field_name, getattr(project, field_name), low, high)
        if message:
            errors.append(message)

    if not project.categories:
        errors.append("At least one category proportion is required.")
    else:
        bad = [
            name for name, ratio in project.categories.items()
            if not is_number(ratio) or ratio < 0 or ratio > 1
        ]
        if bad:
            errors.append(f"Category proportions must be within [0, 1]: {', '.join(bad)}.")
        else:
            total = sum(project.categories.values())
            if abs(total - 1.0) > 0.01:
                warnings.append(
                    f"Category proportions sum to {total:.2f}, not 1.00; they will be normalised."
                )

    numeric_ok = not errors
    if numeric_ok:
        if project.ingredient_cost_ratio + project.packaging_cost_ratio > 0.8:
            warnings.append("Ingredient plus packaging cost ratio exceeds 80% of price.")
        if project.commission_rate + project.platform_fee_rate > 0.4:
            warnings.append("Commission plus platform fee exceeds 40% of price.")
        if project.conversion_rate == 0 and project.daily_customers > 0:
            warnings.append("Conversion rate is 0, so no orders will be forecast.")
        if project.initial_investment == 0:
            warnings.append("Initial investment is 0; payback period will be 0.")
        estimated_revenue = (
            project.avg_item_price * project.daily_customers
            * project.conversion_rate * 30
        )
        fixed = project.monthly_rent + project.monthly_labor_cost + project.monthly_marketing_cost
        if estimated_revenue > 0 and fixed / estimated_revenue > 0.5:
            warnings.append(
                "Rent, labor and marketing exceed 50% of the estimated monthly revenue."
            )
        if project.business_circle_type.strip() == "":
            warnings.append("Business district type is empty; a neutral location factor is used.")

    return errors, warnings


def check_benchmarks(metrics: Mapping[str, float]) -> List[str]:
    """Compare metrics with industry benchmarks and return readable messages."""
    messages: List[str] = []
    for key, value in metrics.items():
        bench = BENCHMARKS.get(key)
        if bench is None or not is_number(value):
            continue
        if bench.higher_is_better:
            meets = value >= bench.benchmark_value
        else:
            meets = value <= bench.benchmark_value
        status = "meets" if meets else "falls short of"
        messages.append(
            f"{key} = {value:.3f} {status} the benchmark {bench.benchmark_value:.3f} "
            f"({bench.source})."
        )
    return messages
