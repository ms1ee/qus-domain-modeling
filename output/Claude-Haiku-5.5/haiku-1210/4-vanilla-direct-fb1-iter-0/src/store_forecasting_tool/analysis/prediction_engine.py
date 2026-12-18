"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy).
Weekday / weekend / holiday fluctuation curves are produced by STL decomposition
of a modelled eight-week demand history.
"""

from __future__ import annotations

import math
from typing import Dict, List

from ..core.project_models import Project, normalize_key
from .time_series import stl_decompose

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.10,
    "transport_hub": 1.25,
    "tourist": 1.15,
    "campus": 1.00,
    "community": 0.95,
    "residential": 0.90,
    "other": 1.00,
}

CATEGORY_APPEAL: Dict[str, float] = {
    "set_meal": 0.90,
    "main_dish": 0.85,
    "staple": 0.80,
    "side_dish": 0.72,
    "drink": 0.75,
    "snack": 0.70,
    "dessert": 0.70,
}
DEFAULT_CATEGORY_APPEAL = 0.75

REFERENCE_PRICE = 30.0
BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95
DEFAULT_IN_STORE_CONVERSION = 0.35
WEEKDAY_PATTERN = (0.92, 0.94, 0.96, 1.00, 1.08, 1.22, 1.16)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.35
HISTORY_WEEKS = 8
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _category_match(project: Project, influence: float) -> float:
    cats = project.normalized_categories()
    if not cats:
        base = 1.0
    else:
        weighted = sum(
            ratio * CATEGORY_APPEAL.get(key, DEFAULT_CATEGORY_APPEAL)
            for key, ratio in cats.items()
        )
        base = _clamp(weighted / DEFAULT_CATEGORY_APPEAL, 0.5, 1.5)
    return base * influence


def _weekly_factors() -> List[float]:
    """Derive normalised day-of-week factors (mean 1.0) with STL on a modelled history."""
    series: List[float] = []
    for i in range(HISTORY_WEEKS * 7):
        wobble = 1.0 + 0.02 * math.sin(i * 0.9)
        series.append(WEEKDAY_PATTERN[i % 7] * wobble * 100.0)

    seasonal = stl_decompose(series, period=7)["seasonal"]
    level = sum(series) / len(series)
    raw: List[float] = []
    for day in range(7):
        values = seasonal[day::7]
        raw.append(level + sum(values) / len(values))
    mean_raw = sum(raw) / 7.0
    if mean_raw <= 0:
        return [1.0] * 7
    return [r / mean_raw for r in raw]


def predict_daily_orders(project: Project) -> Dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, 0.5)
    elasticity = max(0.0, float(project.price_elasticity))
    influence = max(0.0, float(project.category_influence_factor))

    # Tier 1: exposure from location factors
    location_factor = LOCATION_FACTORS.get(normalize_key(project.business_circle_type), 1.0)
    exposure = max(0.0, project.daily_customers) * location_factor

    # Tier 2: in-store conversion from category match
    category_match = _category_match(project, influence)
    base_conversion = project.conversion_rate if project.conversion_rate > 0 else DEFAULT_IN_STORE_CONVERSION
    in_store_conversion = _clamp(base_conversion * category_match, 0.0, 1.0)

    # Tier 3: order conversion from price sensitivity and platform subsidy
    effective_price = project.avg_item_price * (1.0 - subsidy)
    subsidy_uplift = 1.0 + elasticity * subsidy
    if effective_price > 0:
        price_factor = _clamp((REFERENCE_PRICE / effective_price) ** 0.5, 0.5, 1.5)
    else:
        price_factor = 1.5
    order_conversion = _clamp(BASE_ORDER_CONVERSION * subsidy_uplift * price_factor, 0.0, MAX_ORDER_CONVERSION)

    daily_orders = exposure * in_store_conversion * order_conversion

    # Time-period fluctuation curves
    factors = _weekly_factors()
    weekly_orders = [daily_orders * f for f in factors]
    holiday_orders = [daily_orders * HOLIDAY_MULTIPLIER * f for f in factors]
    curves = {
        "weekday": weekly_orders[0:5],
        "weekend": weekly_orders[5:7],
        "holiday": holiday_orders,
    }
    period_average = {
        "weekday": sum(curves["weekday"]) / len(curves["weekday"]),
        "weekend": sum(curves["weekend"]) / len(curves["weekend"]),
        "holiday": sum(curves["holiday"]) / len(curves["holiday"]),
    }

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "in_store_conversion": in_store_conversion,
        "order_conversion": order_conversion,
        "avg_effective_price": effective_price,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": influence,
        "weekly_factors": factors,
        "weekly_orders": weekly_orders,
        "fluctuation_curves": curves,
        "period_average_orders": period_average,
        "weekday_labels": list(WEEKDAY_LABELS),
    }
