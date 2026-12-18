"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure prediction (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)

Fluctuation curves for weekday / weekend / holiday periods are produced with a
built-in STL-style decomposition (trend, seasonal, residual) implemented on pandas.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "cbd": 1.20,
    "office": 1.10,
    "residential": 1.00,
    "university": 1.15,
    "campus": 1.15,
    "tourist": 1.25,
    "mall": 1.30,
    "community": 0.90,
    "transit": 1.20,
    "transit hub": 1.20,
}
DEFAULT_LOCATION_EXPOSURE_FACTOR = 1.0
BASE_ORDER_CONVERSION_RATE = 0.60
CATEGORY_MATCH_FLOOR = 0.60

HISTORY_DAYS = 28
HOLIDAY_DAYS = (21, 22, 23)  # day index, 0 = Monday of the first week
WEEK_PROFILE = (0.95, 0.95, 0.96, 0.98, 1.08, 1.20, 1.15)  # Mon..Sun multipliers
HOLIDAY_MULTIPLIER = 1.35
STL_PERIOD = 7
CURVE_TYPES = ("weekday", "weekend", "holiday")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_EXPOSURE_FACTOR)


def category_match_score(categories: dict[str, float]) -> float:
    """Score in [0.6, 1.0] describing how well the category mix matches diverse demand.

    Uses normalized Shannon entropy of the category proportions: a balanced
    menu structure scores higher than a single-category concentration.
    """
    props = [p for p in categories.values() if p > 0]
    if len(props) <= 1:
        return CATEGORY_MATCH_FLOOR
    total = sum(props)
    entropy = -sum((p / total) * math.log(p / total) for p in props)
    max_entropy = math.log(len(props))
    return CATEGORY_MATCH_FLOOR + (1.0 - CATEGORY_MATCH_FLOOR) * (entropy / max_entropy)


def stl_decompose(values: list[float], period: int = STL_PERIOD, iterations: int = 2
                  ) -> tuple[list[float], list[float], list[float]]:
    """Simplified STL decomposition returning (trend, seasonal, residual).

    The loop alternates between cycle-subseries smoothing (seasonal) and
    centered moving-average detrending (trend), which follows the core STL idea.
    """
    y = pd.Series(values, dtype=float)
    n = len(y)
    trend = pd.Series(float(y.mean()), index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    for _ in range(iterations):
        detrended = y - trend
        cycle = pd.Series(0.0, index=y.index)
        for phase in range(period):
            positions = list(range(phase, n, period))
            if not positions:
                continue
            subseries = detrended.iloc[positions]
            smoothed = subseries.rolling(window=3, center=True, min_periods=1).mean()
            cycle.iloc[positions] = smoothed.tolist()
        seasonal = cycle - cycle.mean()
        deseasonalized = y - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = y - trend - seasonal
    return trend.tolist(), seasonal.tolist(), residual.tolist()


def _build_history(base_orders: float) -> tuple[list[float], list[str]]:
    raw: list[float] = []
    labels: list[str] = []
    for day in range(HISTORY_DAYS):
        dow = day % 7
        if day in HOLIDAY_DAYS:
            multiplier = HOLIDAY_MULTIPLIER
            label = "holiday"
        else:
            multiplier = WEEK_PROFILE[dow]
            label = "weekend" if dow >= 5 else "weekday"
        noise = 1.0 + 0.03 * math.sin(day * 1.7)
        raw.append(multiplier * noise)
        labels.append(label)
    mean_raw = sum(raw) / len(raw)
    values = [base_orders * r / mean_raw for r in raw]
    return values, labels


def _fluctuation_curves(base_orders: float) -> tuple[dict[str, Any], dict[str, float]]:
    values, labels = _build_history(base_orders)
    trend, seasonal, residual = stl_decompose(values, STL_PERIOD)
    curves: dict[str, Any] = {}
    period_averages: dict[str, float] = {}
    for period_type in CURVE_TYPES:
        idx = [i for i, label in enumerate(labels) if label == period_type]
        if not idx:
            continue
        curves[period_type] = {
            "period_type": period_type,
            "trend_component": [trend[i] for i in idx],
            "seasonal_component": [seasonal[i] for i in idx],
            "residual_component": [residual[i] for i in idx],
        }
        fitted = [trend[i] + seasonal[i] for i in idx]
        period_averages[period_type] = sum(fitted) / len(fitted)
    return curves, period_averages


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related conversion metrics for a project.

    Returns a dict with exposure, conversion rates, average daily orders, customer
    unit price (after platform subsidy), and volume fluctuation curves.
    """
    location_factor = get_location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    match_score = category_match_score(project.categories)
    in_store_rate = _clamp(
        project.conversion_rate * match_score * project.category_influence_factor, 0.0, 1.0
    )

    subsidy = project.platform_subsidy_rate
    price_factor = (1.0 - subsidy) ** (-project.price_elasticity_coefficient)
    order_rate = _clamp(BASE_ORDER_CONVERSION_RATE * price_factor, 0.0, 1.0)

    daily_orders = exposure * in_store_rate * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    curves, period_averages = _fluctuation_curves(daily_orders)

    return {
        "exposure_prediction": exposure,
        "location_exposure_factor": location_factor,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "category_match_score": match_score,
        "category_influence_factor": project.category_influence_factor,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": project.price_elasticity_coefficient,
        "average_daily_order_volume": daily_orders,
        "predicted_daily_orders": daily_orders,
        "customer_unit_price": customer_unit_price,
        "volume_fluctuation_curves": curves,
        "period_average_orders": period_averages,
    }
