"""Order volume forecasting engine.

Three-tier conversion chain:
  exposure (location factor) -> in-store conversion (category match)
  -> order conversion (price sensitivity to platform subsidy).
A simplified STL-style decomposition produces the weekday / weekend / holiday
fluctuation curves.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

EXPOSURE_FACTORS: Dict[str, float] = {
    "transport": 1.30,
    "hub": 1.30,
    "tourist": 1.25,
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.15,
    "school": 1.10,
    "mixed": 1.05,
    "community": 0.95,
    "residential": 0.90,
    "suburb": 0.85,
}
DEFAULT_EXPOSURE_FACTOR = 1.0
BASE_IN_STORE_RATE = 0.35
MAX_ORDER_CONVERSION = 0.95
MIN_CATEGORY_MATCH = 0.85
CATEGORY_MATCH_RANGE = 0.30
STL_PERIOD = 7
SYNTHETIC_WEEKS = 8
WEEKDAY_PATTERN = (0.90, 0.92, 0.94, 0.96, 1.08, 1.25, 1.18)  # Mon..Sun demand shape
HOLIDAY_UPLIFT = 1.35
DECOMPOSITION_METHOD = "STL-style decomposition (cycle-subseries smoothing + moving average)"
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def exposure_factor(business_circle_type: str) -> float:
    """Location-based exposure multiplier derived from business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_EXPOSURE_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Score in [0.85, 1.15] rewarding a balanced (diverse) category structure."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if len(values) <= 1:
        diversity = 0.0
    else:
        total = sum(values)
        probs = [v / total for v in values]
        entropy = -sum(p * math.log(p) for p in probs)
        diversity = entropy / math.log(len(values))
    return MIN_CATEGORY_MATCH + CATEGORY_MATCH_RANGE * diversity


def _stl_decompose(series: pd.Series, period: int, iterations: int = 3) -> Dict[str, pd.Series]:
    """Simplified STL: alternating cycle-subseries seasonal smoothing and moving-average trend."""
    values = series.astype(float)
    positions = np.arange(len(values)) % period
    trend = pd.Series(float(values.mean()), index=values.index)
    seasonal = pd.Series(0.0, index=values.index)
    for _ in range(iterations):
        detrended = values - trend
        cycle_means = pd.Series(detrended.to_numpy()).groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series(cycle_means.reindex(positions).to_numpy(), index=values.index)
        deseasonalised = values - seasonal
        trend = deseasonalised.rolling(period, center=True, min_periods=1).mean()
        trend = trend.rolling(2, center=True, min_periods=1).mean()
    residual = values - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _weekly_profile(base: float) -> Tuple[List[float], Dict[str, float]]:
    """Build a synthetic 8-week daily series around ``base``, decompose it, and
    return the normalised 7-day profile (mean equals ``base``)."""
    if base <= 0:
        return [0.0] * 7, {"trend_mean": 0.0, "seasonal_amplitude": 0.0, "residual_std": 0.0}
    n = SYNTHETIC_WEEKS * STL_PERIOD
    dates = pd.date_range("2024-01-01", periods=n, freq="D")  # a Monday
    idx = np.arange(n)
    trend = 1.0 + 0.02 * np.linspace(-1.0, 1.0, n)
    wobble = 1.0 + 0.01 * np.sin(2 * np.pi * idx / (STL_PERIOD * 4))
    weekday = np.asarray(dates.dayofweek)
    pattern = np.array(WEEKDAY_PATTERN)[weekday]
    series = pd.Series(base * pattern * trend * wobble, index=dates)

    components = _stl_decompose(series, STL_PERIOD)
    seasonal = components["seasonal"].to_numpy()
    seasonal_by_day = (
        pd.Series(seasonal).groupby(weekday).mean().reindex(range(7)).fillna(0.0).to_numpy()
    )
    raw = 1.0 + seasonal_by_day / base
    raw = np.clip(raw, 0.05, None)
    factors = raw / raw.mean()
    profile = [float(base * f) for f in factors]
    stats = {
        "trend_mean": float(components["trend"].mean()),
        "seasonal_amplitude": float(seasonal.max() - seasonal.min()),
        "residual_std": float(components["residual"].std(ddof=0)),
    }
    return profile, stats


def predict_daily_orders(project: object) -> Dict[str, object]:
    """Forecast average daily orders, customer unit price and fluctuation curves."""
    exp_factor = exposure_factor(str(project.business_circle_type))  # type: ignore[attr-defined]
    exposures = float(project.daily_customers) * exp_factor  # type: ignore[attr-defined]

    match = category_match_score(project.categories)  # type: ignore[attr-defined]
    in_store_rate = min(1.0, BASE_IN_STORE_RATE * match)

    subsidy_rate = float(project.subsidy_rate)  # type: ignore[attr-defined]
    elasticity = float(project.price_elasticity)  # type: ignore[attr-defined]
    volume_uplift = 1.0 + elasticity * subsidy_rate
    order_rate = min(MAX_ORDER_CONVERSION, float(project.conversion_rate) * volume_uplift)  # type: ignore[attr-defined]

    category_influence = float(project.category_influence)  # type: ignore[attr-defined]
    base_orders = exposures * in_store_rate * order_rate * category_influence

    unit_price = float(project.avg_item_price) * (1.0 - subsidy_rate)  # type: ignore[attr-defined]

    profile, stl_stats = _weekly_profile(base_orders)
    weekday_avg = sum(profile[:5]) / 5.0
    weekend_avg = sum(profile[5:]) / 2.0
    holiday_avg = base_orders * HOLIDAY_UPLIFT

    return {
        "exposure_rate": exp_factor,
        "exposures": exposures,
        "category_match_score": match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": elasticity,
        "subsidy_volume_uplift": volume_uplift,
        "category_influence": category_influence,
        "average_daily_orders": base_orders,
        "customer_unit_price": unit_price,
        "weekly_profile": {name: value for name, value in zip(WEEKDAY_NAMES, profile)},
        "fluctuation_curves": {
            "weekday": weekday_avg,
            "weekend": weekend_avg,
            "holiday": holiday_avg,
        },
        "decomposition_method": DECOMPOSITION_METHOD,
        "stl_components": stl_stats,
    }
