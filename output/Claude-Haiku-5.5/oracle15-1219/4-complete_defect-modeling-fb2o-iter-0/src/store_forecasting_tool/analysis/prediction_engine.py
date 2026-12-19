"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy).
A simplified STL-style decomposition then produces weekday / weekend / holiday
order fluctuation curves.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "cbd": 1.25,
    "business district": 1.20,
    "transit hub": 1.25,
    "shopping mall": 1.20,
    "mall": 1.20,
    "office": 1.15,
    "tourist": 1.15,
    "university": 1.10,
    "campus": 1.10,
    "street": 1.00,
    "community": 0.95,
    "residential": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0

CATEGORY_PROFILES: Dict[str, Dict[str, float]] = {
    "staple": {"appeal": 1.00, "price_factor": 1.00},
    "main": {"appeal": 1.00, "price_factor": 1.00},
    "main meal": {"appeal": 1.00, "price_factor": 1.00},
    "meal": {"appeal": 1.00, "price_factor": 1.00},
    "combo": {"appeal": 1.15, "price_factor": 1.30},
    "set meal": {"appeal": 1.15, "price_factor": 1.30},
    "snack": {"appeal": 1.05, "price_factor": 0.60},
    "dessert": {"appeal": 1.10, "price_factor": 0.55},
    "side": {"appeal": 0.95, "price_factor": 0.50},
    "drink": {"appeal": 0.90, "price_factor": 0.45},
    "beverage": {"appeal": 0.90, "price_factor": 0.45},
}
DEFAULT_CATEGORY_PROFILE: Dict[str, float] = {"appeal": 1.0, "price_factor": 1.0}

BASE_ORDER_CONVERSION = 0.62
MAX_ORDER_CONVERSION = 0.95
WEEK_LENGTH = 7
HISTORY_WEEKS = 8
WEEKDAY_PATTERN = (0.88, 0.90, 0.94, 0.98, 1.08, 1.22, 1.20)  # Monday .. Sunday
HOLIDAY_INDICES = (10, 11, 12)  # positions of a 3-day holiday in the history window
HOLIDAY_UPLIFT = 1.25
HOURLY_PROFILE = (
    0.0, 0.0, 0.0, 0.0, 0.0, 0.01, 0.02, 0.04, 0.05, 0.04, 0.05, 0.10,
    0.14, 0.08, 0.04, 0.03, 0.03, 0.04, 0.06, 0.09, 0.10, 0.06, 0.03, 0.01,
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    key = str(business_circle_type or "").strip().lower()
    if key in LOCATION_FACTORS:
        return LOCATION_FACTORS[key]
    for known, factor in LOCATION_FACTORS.items():
        if known in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def get_category_profile(name: str) -> Dict[str, float]:
    """Appeal and price profile for a category name."""
    key = str(name).strip().lower()
    if key in CATEGORY_PROFILES:
        return CATEGORY_PROFILES[key]
    for known, profile in CATEGORY_PROFILES.items():
        if known in key:
            return profile
    return DEFAULT_CATEGORY_PROFILE


def get_category_price_factor(name: str) -> float:
    """Price level of a category relative to the store's average item price."""
    return get_category_profile(name)["price_factor"]


def get_category_match(categories: Dict[str, float]) -> float:
    """Proportion-weighted category appeal score."""
    total = sum(max(float(v), 0.0) for v in categories.values())
    if total <= 0:
        return 1.0
    score = sum(
        max(float(v), 0.0) * get_category_profile(name)["appeal"]
        for name, v in categories.items()
    )
    return score / total


def calc_in_store_conversion(project: Project) -> float:
    """In-store conversion rate adjusted by category match and influence factor."""
    rate = (
        project.conversion_rate
        * get_category_match(project.categories)
        * project.category_influence_factor
    )
    return _clamp(rate, 0.0, 1.0)


def calc_order_conversion(project: Project) -> float:
    """Order conversion rate under platform subsidy using a price elasticity model.

    A subsidy lowers the customer price by ``subsidy_rate``; the demand response
    is ``elasticity * price change``, so the order conversion rises by
    ``elasticity * subsidy_rate`` relative to the base conversion.
    """
    subsidy = _clamp(project.subsidy_rate, 0.0, 0.99)
    rate = BASE_ORDER_CONVERSION * (1.0 + project.price_elasticity * subsidy)
    return _clamp(rate, 0.0, MAX_ORDER_CONVERSION)


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    subsidy = _clamp(project.subsidy_rate, 0.0, 0.99)
    return project.avg_item_price * (1.0 - subsidy)


def build_order_history(base_orders: float, weeks: int = HISTORY_WEEKS) -> List[float]:
    """Build a daily order history from the base volume and the weekly profile."""
    history: List[float] = []
    for day in range(weeks * WEEK_LENGTH):
        value = base_orders * WEEKDAY_PATTERN[day % WEEK_LENGTH]
        if day in HOLIDAY_INDICES:
            value *= HOLIDAY_UPLIFT
        history.append(value)
    return history


def stl_like_decompose(values: Sequence[float], period: int = WEEK_LENGTH) -> Dict[str, List[float]]:
    """Simplified STL-style additive-multiplicative decomposition.

    Trend: centered moving average over one seasonal period.
    Seasonal: mean detrended ratio per position in the period, normalized to mean 1.
    Residual: the remaining multiplicative component.
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n == 0:
        return {"trend": [], "seasonal": [1.0] * period, "residual": []}

    trend = series.rolling(window=period, center=True, min_periods=period).mean()
    if trend.isna().all():
        trend = pd.Series([float(series.mean())] * n, dtype=float)
    else:
        trend = trend.ffill().bfill()
    safe_trend = trend.where(trend.abs() > 1e-12, 1.0)

    ratio = series / safe_trend
    raw_seasonal: List[float] = []
    for i in range(period):
        part = ratio.iloc[i::period]
        raw_seasonal.append(float(part.mean()) if len(part) else 1.0)
    mean_seasonal = _mean(raw_seasonal)
    if abs(mean_seasonal) < 1e-12:
        seasonal = [1.0] * period
    else:
        seasonal = [s / mean_seasonal for s in raw_seasonal]

    seasonal_full = pd.Series([seasonal[i % period] for i in range(n)], dtype=float)
    residual = (series / (safe_trend * seasonal_full))
    residual = residual.replace([float("inf"), float("-inf")], 1.0).fillna(1.0)

    return {
        "trend": [float(x) for x in trend],
        "seasonal": seasonal,
        "residual": [float(x) for x in residual],
    }


def _holiday_factor(history: Sequence[float], trend: Sequence[float]) -> float:
    ratios = []
    for index in HOLIDAY_INDICES:
        if index < len(history) and index < len(trend) and abs(trend[index]) > 1e-12:
            ratios.append(history[index] / trend[index])
    return _mean(ratios) if ratios else HOLIDAY_UPLIFT


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and period fluctuation curves for a project."""
    location_factor = get_location_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = get_category_match(project.categories)
    in_store_rate = calc_in_store_conversion(project)
    order_rate = calc_order_conversion(project)

    predicted_orders = max(exposure * in_store_rate * order_rate, 0.0)
    unit_price = effective_unit_price(project)

    history = build_order_history(predicted_orders)
    decomposition = stl_like_decompose(history, WEEK_LENGTH)
    seasonal = decomposition["seasonal"]
    holiday_factor = _holiday_factor(history, decomposition["trend"])

    period_factors = {
        "weekday": _mean(seasonal[:5]),
        "weekend": _mean(seasonal[5:]),
        "holiday": holiday_factor,
    }
    period_daily_orders = {
        name: predicted_orders * factor for name, factor in period_factors.items()
    }

    hourly_total = sum(HOURLY_PROFILE)
    hourly_share = [share / hourly_total for share in HOURLY_PROFILE]
    period_order_curves = {
        name: [daily * share for share in hourly_share]
        for name, daily in period_daily_orders.items()
    }

    conversion_chain = [
        {"stage_name": "exposure", "conversion_rate": location_factor, "value": exposure},
        {"stage_name": "in_store_conversion", "conversion_rate": in_store_rate, "value": exposure * in_store_rate},
        {"stage_name": "order_conversion", "conversion_rate": order_rate, "value": predicted_orders},
    ]

    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": category_match,
        "category_influence_factor": project.category_influence_factor,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "effective_unit_price": unit_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "predicted_daily_orders": predicted_orders,
        "conversion_chain": conversion_chain,
        "stl_decomposition": decomposition,
        "weekly_daily_orders": [predicted_orders * s for s in seasonal],
        "period_factors": period_factors,
        "period_daily_orders": period_daily_orders,
        "period_order_curves": period_order_curves,
    }
