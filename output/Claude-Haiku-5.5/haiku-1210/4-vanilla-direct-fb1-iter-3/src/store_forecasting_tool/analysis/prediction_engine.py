"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors)
      -> in-store conversion (category match)
      -> order conversion (price sensitivity and platform subsidy elasticity)
"""

from __future__ import annotations

from typing import Any

from ..core.project_models import Project
from .time_series import DAY_NAMES, build_order_history, stl_decompose

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.60
BENCHMARK_PRICE = 35.0
DEFAULT_LOCATION_FACTOR = 1.0

LOCATION_FACTORS: dict[str, float] = {
    "cbd": 1.20,
    "business district": 1.20,
    "transit hub": 1.25,
    "commercial street": 1.15,
    "campus": 1.10,
    "community": 1.00,
    "residential": 1.00,
    "suburban": 0.90,
    "tourist": 0.95,
    "industrial park": 0.85,
}


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    if key in LOCATION_FACTORS:
        return LOCATION_FACTORS[key]
    for label, factor in LOCATION_FACTORS.items():
        if label in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _mean(values) -> float:
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def validate_forecast_parameters(subsidy_rate: float, price_elasticity: float,
                                 category_influence: float) -> None:
    if not 0.0 <= subsidy_rate < 0.5:
        raise ValueError("subsidy_rate must be in [0, 0.5).")
    if not 0.0 <= price_elasticity <= 5.0:
        raise ValueError("price_elasticity must be in [0, 5].")
    if not 0.0 < category_influence <= 3.0:
        raise ValueError("category_influence must be in (0, 3].")


def build_fluctuation_curves(base_orders: float, weeks: int = 8, seed: int = 2024) -> dict[str, Any]:
    """Weekday / weekend / holiday order curves from an STL decomposition."""
    values, holidays = build_order_history(base_orders, weeks=weeks, seed=seed)
    n = len(values)
    components = stl_decompose(values, period=7)
    seasonal = components["seasonal"]

    level = _mean(values)
    if level > 0:
        dow_levels = [level + _mean(seasonal[i] for i in range(d, n, 7)) for d in range(7)]
        mean_level = _mean(dow_levels)
        factors = [x / mean_level for x in dow_levels] if mean_level > 0 else [1.0] * 7
    else:
        factors = [1.0] * 7

    deseasonalized = [
        values[i] / factors[i % 7] if factors[i % 7] > 0 else values[i] for i in range(n)
    ]
    holiday_vals = [deseasonalized[i] for i in range(n) if i in holidays]
    normal_vals = [deseasonalized[i] for i in range(n) if i not in holidays]
    holiday_mult = (
        _mean(holiday_vals) / _mean(normal_vals)
        if holiday_vals and normal_vals and _mean(normal_vals) > 0
        else 1.0
    )

    weekday_mult = _mean(factors[0:5])
    weekend_mult = _mean(factors[5:7])
    return {
        "method": "STL (simplified, period=7)",
        "history_days": n,
        "weekly_profile": {
            DAY_NAMES[d]: round(base_orders * factors[d], 2) for d in range(7)
        },
        "period_multipliers": {
            "weekday": round(weekday_mult, 4),
            "weekend": round(weekend_mult, 4),
            "holiday": round(holiday_mult, 4),
        },
        "period_orders": {
            "weekday": round(base_orders * weekday_mult, 2),
            "weekend": round(base_orders * weekend_mult, 2),
            "holiday": round(base_orders * holiday_mult, 2),
        },
    }


def predict_daily_orders(
    project: Project,
    *,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict[str, Any]:
    """Predict average daily orders and the period fluctuation curves.

    Optional keyword arguments are the adjustable scenario parameters; calling
    with only ``project`` uses the documented defaults (5%, 1.5, 1.0).
    """
    validate_forecast_parameters(subsidy_rate, price_elasticity, category_influence)

    price = float(project.avg_item_price)

    # Tier 1: exposure from location factors
    location_factor = get_location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    # Tier 2: in-store conversion from category match and influence factor
    diversity = project.category_diversity()
    category_match = 0.85 + 0.30 * diversity
    in_store_conversion = _clamp(
        project.conversion_rate * category_match * category_influence, 0.0, 1.0
    )

    # Tier 3: order conversion from price sensitivity and subsidy elasticity
    customer_unit_price = price * (1.0 - subsidy_rate)
    subsidy_multiplier = (1.0 - subsidy_rate) ** (-price_elasticity)
    price_factor = _clamp((BENCHMARK_PRICE / price) ** 0.5, 0.7, 1.3)
    order_conversion = _clamp(
        BASE_ORDER_CONVERSION * price_factor * subsidy_multiplier, 0.0, 1.0
    )

    predicted = exposure * in_store_conversion * order_conversion
    fluctuation = build_fluctuation_curves(predicted)

    return {
        "predicted_daily_orders": predicted,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_diversity": diversity,
        "category_match": category_match,
        "category_influence": category_influence,
        "in_store_conversion": in_store_conversion,
        "price_factor": price_factor,
        "order_conversion": order_conversion,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "subsidy_multiplier": subsidy_multiplier,
        "customer_unit_price": customer_unit_price,
        "fluctuation_curves": fluctuation,
    }
