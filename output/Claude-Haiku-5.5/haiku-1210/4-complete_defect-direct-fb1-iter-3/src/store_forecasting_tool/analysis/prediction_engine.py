"""Three-tier order volume forecasting engine with STL-style seasonal decomposition."""

from __future__ import annotations

from typing import Dict, Tuple

import numpy as np
import pandas as pd

from ..core.project_models import Project

BASE_ORDER_CONVERSION = 0.85
HOLIDAY_UPLIFT = 1.20
STL_PERIOD = 7
STL_ITERATIONS = 3
HISTORY_DAYS = 28

# Location (exposure) factors by business district type
LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.20,
    "office": 1.10,
    "tourist": 1.15,
    "residential": 1.00,
    "campus": 0.95,
    "community": 0.90,
}

# (weekday level, weekend level) used to build the synthetic 4-week order history
PERIOD_WEIGHTS = {
    "office": (1.10, 0.80),
    "commercial": (1.00, 1.10),
    "residential": (0.95, 1.15),
    "tourist": (0.90, 1.25),
    "campus": (1.05, 0.90),
    "community": (0.95, 1.10),
}


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _circle_key(circle_type: str) -> str:
    return str(circle_type).strip().lower()


def compute_category_match(categories: Dict[str, float]) -> float:
    """Category match score in [0.9, 1.1]: a more diversified mix converts better."""
    ratios = [max(0.0, float(v)) for v in categories.values()]
    total = sum(ratios)
    if total <= 0:
        return 0.9
    shares = [r / total for r in ratios]
    hhi = sum(s * s for s in shares)
    diversity = 1.0 - hhi
    return 0.9 + 0.2 * diversity


def stl_decompose(
    series: pd.Series, period: int = STL_PERIOD, iterations: int = STL_ITERATIONS
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Simplified STL decomposition (pandas only): returns (trend, seasonal, residual).

    The loop alternates between cycle-subseries smoothing (mean per position within the
    period) for the seasonal component and centred moving-average smoothing for the trend.
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True)
    n = len(values)
    positions = pd.Series(np.arange(n) % period)
    trend = pd.Series(np.full(n, float(values.mean())))
    seasonal = pd.Series(np.zeros(n))
    for _ in range(iterations):
        detrended = values - trend
        cycle_means = detrended.groupby(positions).mean()
        seasonal_raw = positions.map(cycle_means).astype(float)
        seasonal = seasonal_raw - seasonal_raw.mean()
        deseasonal = values - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
    residual = values - trend - seasonal
    return trend, seasonal, residual


def build_weekly_profile(circle_type: str) -> np.ndarray:
    """Return a 7-value day-of-week profile (Monday..Sunday) whose mean is 1."""
    weekday_level, weekend_level = PERIOD_WEIGHTS.get(_circle_key(circle_type), (1.0, 1.0))
    days = np.arange(HISTORY_DAYS)
    history = pd.Series(np.where(days % 7 < 5, weekday_level, weekend_level), dtype=float)
    trend, seasonal, _ = stl_decompose(history)
    fitted = trend + seasonal
    dow = pd.Series(days % 7)
    profile = fitted.groupby(dow).mean().reindex(range(7)).to_numpy(dtype=float)
    return profile / profile.mean()


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Forecast daily orders with the exposure -> in-store conversion -> order conversion chain.

    Returns a dictionary including ``predicted_daily_orders`` (average daily orders),
    period volumes for weekday/weekend/holiday, and a Monday..Sunday fluctuation curve.
    """
    circle = _circle_key(project.business_circle_type)

    # Tier 1: exposure prediction from location factors
    exposure_factor = LOCATION_EXPOSURE_FACTORS.get(circle, 1.0)
    exposure_visitors = max(project.daily_customers, 0.0) * exposure_factor

    # Tier 2: in-store conversion from category match and category influence
    category_match = compute_category_match(project.categories)
    in_store_rate = _clip(
        project.conversion_rate * category_match * project.category_influence_factor, 0.0, 1.0
    )

    # Tier 3: order conversion adjusted by platform subsidy through price elasticity
    price_lift = project.price_elasticity * project.subsidy_rate
    order_rate = _clip(BASE_ORDER_CONVERSION * (1.0 + price_lift), 0.0, 1.0)

    base_orders = exposure_visitors * in_store_rate * order_rate

    profile = build_weekly_profile(circle)
    daily_curve = [float(base_orders * p) for p in profile]
    weekday_orders = float(base_orders * np.mean(profile[:5]))
    weekend_orders = float(base_orders * np.mean(profile[5:]))
    holiday_orders = float(weekend_orders * HOLIDAY_UPLIFT)

    return {
        "exposure_factor": float(exposure_factor),
        "exposure_visitors": float(exposure_visitors),
        "category_match_score": float(category_match),
        "in_store_conversion_rate": float(in_store_rate),
        "category_influence_factor": float(project.category_influence_factor),
        "subsidy_rate": float(project.subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "price_lift": float(price_lift),
        "order_conversion_rate": float(order_rate),
        "predicted_daily_orders": float(base_orders),
        "period_order_volumes": {
            "weekday": weekday_orders,
            "weekend": weekend_orders,
            "holiday": holiday_orders,
        },
        "daily_fluctuation_curve": daily_curve,
    }
