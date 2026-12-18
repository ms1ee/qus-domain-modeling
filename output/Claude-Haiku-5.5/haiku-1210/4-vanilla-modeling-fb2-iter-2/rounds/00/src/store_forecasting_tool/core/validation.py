"""Range checks, logical consistency checks and industry benchmarks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class Benchmark:
    """Industry-standard reference value for a critical metric."""

    metric_name: str
    industry_value: float
    unit: str
    higher_is_better: bool = False


BENCHMARKS: Dict[str, Benchmark] = {
    "ingredient_cost_ratio": Benchmark("ingredient_cost_ratio", 0.30, "ratio"),
    "packaging_cost_ratio": Benchmark("packaging_cost_ratio", 0.05, "ratio"),
    "commission_rate": Benchmark("commission_rate", 0.18, "ratio"),
    "platform_fee_rate": Benchmark("platform_fee_rate", 0.20, "ratio"),
    "gross_profit_margin": Benchmark("gross_profit_margin", 0.65, "ratio", True),
    "labor_cost_ratio": Benchmark("labor_cost_ratio", 0.25, "ratio"),
    "rent_cost_ratio": Benchmark("rent_cost_ratio", 0.10, "ratio"),
    "payback_period_months": Benchmark("payback_period_months", 24.0, "months"),
    "conversion_rate": Benchmark("conversion_rate", 0.45, "ratio", True),
}

# field name -> (minimum, maximum, message shown on violation)
RANGE_RULES: Dict[str, Tuple[float, float, str]] = {
    "longitude": (-180.0, 180.0, "Longitude must be between -180 and 180 degrees."),
    "latitude": (-90.0, 90.0, "Latitude must be between -90 and 90 degrees."),
    "avg_item_price": (1.0, 1000.0, "Average item price must be a positive amount in CNY."),
    "daily_customers": (0.0, 100000.0, "Daily customer traffic must be non-negative."),
    "conversion_rate": (0.0, 1.0, "Conversion rate must be a fraction between 0 and 1."),
    "ingredient_cost_ratio": (0.0, 1.0, "Ingredient cost ratio must be between 0 and 1."),
    "packaging_cost_ratio": (0.0, 0.5, "Packaging cost ratio should be between 0 and 0.5."),
    "monthly_rent": (0.0, 10_000_000.0, "Monthly rent must be non-negative."),
    "monthly_labor_cost": (0.0, 10_000_000.0, "Monthly labor cost must be non-negative."),
    "monthly_marketing_cost": (0.0, 10_000_000.0, "Monthly marketing cost must be non-negative."),
    "commission_rate": (0.0, 0.5, "Commission rate should be between 0 and 0.5."),
    "platform_fee_rate": (0.0, 0.5, "Platform fee rate should be between 0 and 0.5."),
    "initial_investment": (0.0, 100_000_000.0, "Initial investment must be non-negative."),
    "subsidy_rate": (0.0, 0.5, "Platform subsidy rate should be between 0 and 0.5."),
    "price_elasticity": (0.0, 5.0, "Price elasticity coefficient should be between 0 and 5."),
    "category_influence": (0.0, 3.0, "Category influence factor should be between 0 and 3."),
}

_TEXT_FIELDS = ("name", "city", "area", "business_circle_type")


def _as_float(value: object) -> float | None:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def validate_project(project: object) -> Dict[str, List[str]]:
    """Run range checks and logical consistency checks.

    Returns a dict with ``"errors"`` (must be fixed) and ``"warnings"``
    (consistency prompts and soft warnings).
    """
    errors: List[str] = []
    warnings: List[str] = []

    for field_name, (low, high, message) in RANGE_RULES.items():
        raw = getattr(project, field_name, None)
        value = _as_float(raw)
        if value is None:
            errors.append(f"{field_name} is missing or not a number.")
            continue
        if not low <= value <= high:
            errors.append(f"{field_name} = {value} is outside [{low}, {high}]. {message}")

    for text_field in _TEXT_FIELDS:
        if not str(getattr(project, text_field, "") or "").strip():
            errors.append(f"{text_field} must not be empty.")

    categories = getattr(project, "categories", None) or {}
    if not categories:
        errors.append("At least one category with a proportion is required.")
    else:
        values = [_as_float(v) for v in categories.values()]
        if any(v is None or v < 0 or v > 1 for v in values):
            errors.append("Each category proportion must be between 0 and 1.")
        else:
            total = sum(values)  # type: ignore[arg-type]
            if abs(total - 1.0) > 0.01:
                errors.append(
                    f"Category proportions sum to {total:.2f}; they must sum to 1.00."
                )

    def _val(name: str) -> float:
        return _as_float(getattr(project, name, 0.0)) or 0.0

    variable_ratio = (
        _val("ingredient_cost_ratio")
        + _val("packaging_cost_ratio")
        + _val("commission_rate")
        + _val("platform_fee_rate")
    )
    if variable_ratio >= 1.0:
        errors.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue, which leaves no margin."
        )
    elif variable_ratio >= 0.8:
        warnings.append(
            f"Variable cost ratios total {variable_ratio:.0%} of revenue; margins will be very thin."
        )

    if _val("conversion_rate") > 0.8:
        warnings.append("Conversion rate above 80% is unusually high; please confirm the input.")
    if _val("initial_investment") == 0:
        warnings.append("Initial investment is zero; payback period will be reported as 0 months.")
    if _val("subsidy_rate") > 0.2:
        warnings.append("Platform subsidy rate above 20% is aggressive; check the subsidy assumption.")

    return {"errors": errors, "warnings": warnings}


def compare_with_benchmarks(metrics: Dict[str, object]) -> List[Dict[str, object]]:
    """Compare metric values with industry benchmarks.

    Returns a list of dicts with keys ``metric``, ``value``, ``benchmark``,
    ``unit``, ``status`` (``"meets"``, ``"below"`` or ``"above"``).
    Non-finite values are skipped.
    """
    rows: List[Dict[str, object]] = []
    for key, bench in BENCHMARKS.items():
        if key not in metrics:
            continue
        value = _as_float(metrics[key])
        if value is None:
            continue
        if bench.higher_is_better:
            status = "meets" if value >= bench.industry_value else "below"
        else:
            status = "meets" if value <= bench.industry_value else "above"
        rows.append(
            {
                "metric": key,
                "value": value,
                "benchmark": bench.industry_value,
                "unit": bench.unit,
                "status": status,
            }
        )
    return rows
