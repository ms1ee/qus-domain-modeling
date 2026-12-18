"""Input range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

# Allowed ranges (inclusive) for numeric inputs.
NUMERIC_FIELD_RANGES: Dict[str, Tuple[float, float]] = {
    "longitude": (-180.0, 180.0),
    "latitude": (-90.0, 90.0),
    "avg_item_price": (0.01, 1000.0),
    "daily_customers": (0.0, 1_000_000.0),
    "conversion_rate": (0.0, 1.0),
    "ingredient_cost_ratio": (0.0, 1.0),
    "packaging_cost_ratio": (0.0, 0.5),
    "monthly_rent": (0.0, 10_000_000.0),
    "monthly_labor_cost": (0.0, 10_000_000.0),
    "monthly_marketing_cost": (0.0, 10_000_000.0),
    "commission_rate": (0.0, 0.5),
    "platform_fee_rate": (0.0, 0.2),
    "initial_investment": (0.0, 100_000_000.0),
    "subsidy_rate": (0.0, 0.5),
    "price_elasticity": (0.0, 5.0),
    "category_influence": (0.0, 3.0),
}

# Numeric attributes of a Project that are validated as a whole.
VALIDATED_PROJECT_FIELDS = (
    "longitude",
    "latitude",
    "avg_item_price",
    "daily_customers",
    "conversion_rate",
    "ingredient_cost_ratio",
    "packaging_cost_ratio",
    "monthly_rent",
    "monthly_labor_cost",
    "monthly_marketing_cost",
    "commission_rate",
    "platform_fee_rate",
    "initial_investment",
    "subsidy_rate",
    "price_elasticity",
)


@dataclass(frozen=True)
class Benchmark:
    """An industry reference value for a critical metric."""

    metric_name: str
    reference_value: float
    source: str
    higher_is_better: bool = False


BENCHMARKS: Dict[str, Benchmark] = {
    "ingredient_cost_ratio": Benchmark(
        "ingredient_cost_ratio", 0.30, "chain-restaurant industry average"
    ),
    "packaging_cost_ratio": Benchmark(
        "packaging_cost_ratio", 0.05, "takeaway packaging industry average"
    ),
    "commission_rate": Benchmark(
        "commission_rate", 0.18, "delivery platform typical commission"
    ),
    "platform_fee_rate": Benchmark(
        "platform_fee_rate", 0.006, "payment channel typical fee"
    ),
    "conversion_rate": Benchmark(
        "conversion_rate", 0.35, "in-store conversion reference", higher_is_better=True
    ),
}


def validate_field(field: str, value: Any) -> Optional[str]:
    """Return an error message if ``value`` is outside the allowed range, else None."""
    bounds = NUMERIC_FIELD_RANGES.get(field)
    if bounds is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return f"{field} must be a number"
    low, high = bounds
    if number < low or number > high:
        return f"{field} must be between {low:g} and {high:g} (got {number:g})"
    return None


def compare_with_benchmarks(project: Any) -> List[str]:
    """Compare critical ratios of a project with industry benchmarks."""
    messages: List[str] = []
    for metric, bench in BENCHMARKS.items():
        value = getattr(project, metric, None)
        if value is None:
            continue
        value = float(value)
        if bench.higher_is_better:
            if value < bench.reference_value * 0.8:
                messages.append(
                    f"{metric} = {value:.1%} is below the benchmark of "
                    f"{bench.reference_value:.1%} ({bench.source})"
                )
        elif value > bench.reference_value * 1.2:
            messages.append(
                f"{metric} = {value:.1%} is above the benchmark of "
                f"{bench.reference_value:.1%} ({bench.source})"
            )
    return messages


def validate_project(project: Any) -> Tuple[List[str], List[str]]:
    """Run range checks and logical consistency checks.

    Returns ``(errors, warnings)``. Errors make the project unusable for analysis.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not str(project.name).strip():
        errors.append("store name is empty")

    for field in VALIDATED_PROJECT_FIELDS:
        problem = validate_field(field, getattr(project, field))
        if problem:
            errors.append(problem)

    categories = dict(project.categories)
    if not categories:
        errors.append("at least one category is required")
    else:
        if any(value < 0 for value in categories.values()):
            errors.append("category proportions must be non-negative")
        total = sum(categories.values())
        if abs(total - 1.0) > 0.01:
            errors.append(f"category proportions sum to {total:.2f}, expected 1.00")

    cost_ratio_sum = (
        project.ingredient_cost_ratio
        + project.packaging_cost_ratio
        + project.commission_rate
        + project.platform_fee_rate
    )
    if cost_ratio_sum >= 1.0:
        errors.append(
            f"variable cost ratios sum to {cost_ratio_sum:.1%}, which leaves no contribution margin"
        )
    elif cost_ratio_sum >= 0.85:
        warnings.append(
            f"variable cost ratios sum to {cost_ratio_sum:.1%}; the contribution margin is very thin"
        )

    if project.longitude == 0 and project.latitude == 0:
        warnings.append("coordinates are (0, 0); please verify the physical location")
    if project.initial_investment == 0:
        warnings.append("initial investment is zero; payback period will be reported as 0 months")
    if project.subsidy_rate > 0.2:
        warnings.append("platform subsidy rate above 20% is unusually high")

    warnings.extend(compare_with_benchmarks(project))
    return errors, warnings
