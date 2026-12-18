"""Order volume forecasting engine.

Three-tier conversion chain:
  1. exposure prediction (location factor)
  2. in-store conversion (category match)
  3. order conversion (price sensitivity, platform subsidy)

A synthetic daily series reflecting the weekday/weekend/holiday profile of the
business district is decomposed with an STL-style procedure (iterated seasonal-trend
decomposition: rolling-mean trend, day-of-week cycle-subseries smoothing) to derive
fluctuation curves for weekdays, weekends and holidays.
"""
from __future__ import annotations

import math
from typing import Dict, List, Tuple

import pandas as pd

from ..core.project_models import Project
from ..core.reference_data import canonical_circle_type

BASE_ORDER_CONVERSION = 0.70
MAX_SUBSIDY_RATE = 0.95
SERIES_START = "2024-01-01"
SERIES_WEEKS = 8
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PERIOD_TYPES = ("weekday", "weekend", "holiday")
HOLIDAY_DATES = frozenset({
    "2024-01-01",
    "2024-02-10", "2024-02-11", "2024-02-12", "2024-02-13",
    "2024-02-14", "2024-02-15", "2024-02-16", "2024-02-17",
})

CIRCLE_PROFILES = {
    "core": {
        "exposure": 1.30,
        "weekly": [1.00, 1.00, 1.00, 1.05, 1.10, 1.25, 1.20],
        "holiday": 1.20,
    },
    "office": {
        "exposure": 1.10,
        "weekly": [1.10, 1.15, 1.10, 1.10, 1.05, 0.70, 0.60],
        "holiday": 0.80,
    },
    "community": {
        "exposure": 0.90,
        "weekly": [0.95, 0.95, 0.95, 1.00, 1.05, 1.20, 1.15],
        "holiday": 1.10,
    },
    "campus": {
        "exposure": 1.00,
        "weekly": [1.05, 1.05, 1.05, 1.05, 1.00, 0.80, 0.75],
        "holiday": 0.90,
    },
    "scenic": {
        "exposure": 1.20,
        "weekly": [0.80, 0.80, 0.85, 0.90, 1.10, 1.35, 1.30],
        "holiday": 1.50,
    },
    "transport": {
        "exposure": 1.25,
        "weekly": [1.00, 1.00, 1.00, 1.00, 1.05, 1.05, 1.00],
        "holiday": 1.25,
    },
}
DEFAULT_PROFILE = {"exposure": 1.0, "weekly": [1.0] * 7, "holiday": 1.1}


def _normalized_weekly(weekly: List[float]) -> List[float]:
    mean = sum(weekly) / len(weekly)
    return [w / mean for w in weekly]


def get_circle_profile(project: Project) -> dict:
    """Return the exposure factor, normalised weekly pattern and holiday multiplier."""
    key = canonical_circle_type(project.business_circle_type)
    profile = CIRCLE_PROFILES.get(key, DEFAULT_PROFILE)
    return {
        "exposure": float(profile["exposure"]),
        "weekly": _normalized_weekly(profile["weekly"]),
        "holiday": float(profile["holiday"]),
    }


def category_diversity(categories: Dict[str, float]) -> float:
    """Normalised entropy of the category mix in [0, 1]."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(ratios)
    if len(ratios) <= 1 or total <= 0:
        return 0.0
    probabilities = [r / total for r in ratios]
    entropy = -sum(p * math.log(p) for p in probabilities)
    return entropy / math.log(len(probabilities))


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> pd.DataFrame:
    """STL-style decomposition into observed, trend, seasonal and residual components.

    The trend is a centred rolling mean of the deseasonalised series with window
    `period`; the seasonal component is the day-of-week cycle-subseries mean of the
    detrended series, centred to zero mean. Both steps are iterated.
    """
    observed = series.astype(float)
    weekday = pd.Series(observed.index.dayofweek, index=observed.index)
    seasonal = pd.Series(0.0, index=observed.index)
    trend = observed.copy()
    for _ in range(iterations):
        deseasonal = observed - seasonal
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
        detrended = observed - trend
        cycle = detrended.groupby(weekday).mean()
        seasonal = weekday.map(cycle - cycle.mean()).astype(float)
    residual = observed - trend - seasonal
    return pd.DataFrame({
        "observed": observed,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    })


def _is_holiday(ts: pd.Timestamp) -> bool:
    return ts.strftime("%Y-%m-%d") in HOLIDAY_DATES


def _period_type(ts: pd.Timestamp) -> str:
    if _is_holiday(ts):
        return "holiday"
    return "weekend" if ts.dayofweek >= 5 else "weekday"


def build_daily_series(base_orders: float, profile: dict) -> pd.Series:
    """Build a synthetic daily order series for SERIES_WEEKS weeks."""
    index = pd.date_range(SERIES_START, periods=SERIES_WEEKS * 7, freq="D")
    values = []
    for ts in index:
        multiplier = profile["weekly"][ts.dayofweek]
        if _is_holiday(ts):
            multiplier *= profile["holiday"]
        values.append(base_orders * multiplier)
    return pd.Series(values, index=index, name="daily_orders")


def _curves(predicted: float, profile: dict) -> Tuple[dict, dict, dict]:
    """Return (period curves, weekly profile, STL components) for the predicted level."""
    if predicted <= 0:
        return (
            {k: 0.0 for k in PERIOD_TYPES},
            {d: 0.0 for d in DAY_NAMES},
            {"trend_mean": 0.0, "seasonal_amplitude": 0.0, "residual_std": 0.0},
        )
    series = build_daily_series(predicted, profile)
    decomposition = stl_decompose(series)
    ratio = (decomposition["observed"] / decomposition["trend"]).replace(
        [float("inf"), float("-inf")], float("nan")
    ).dropna()
    overall = float(ratio.mean())

    types = pd.Series([_period_type(ts) for ts in ratio.index], index=ratio.index)
    type_levels = ratio.groupby(types).mean()
    weekday = pd.Series([ts.dayofweek for ts in ratio.index], index=ratio.index)
    weekday_levels = ratio.groupby(weekday).mean()

    curves = {
        k: round(predicted * float(type_levels.get(k, overall)) / overall, 2)
        for k in PERIOD_TYPES
    }
    weekly_profile = {
        DAY_NAMES[d]: round(predicted * float(weekday_levels.get(d, overall)) / overall, 2)
        for d in range(7)
    }
    seasonal = decomposition["seasonal"]
    components = {
        "trend_mean": round(float(decomposition["trend"].mean()), 2),
        "seasonal_amplitude": round(float(seasonal.max() - seasonal.min()), 2),
        "residual_std": round(float(decomposition["residual"].std()), 2),
    }
    return curves, weekly_profile, components


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders through the three-tier conversion chain."""
    profile = get_circle_profile(project)

    # Tier 1: exposure from location factors
    exposure = max(0.0, float(project.daily_customers)) * profile["exposure"]

    # Tier 2: in-store conversion adjusted by category match
    diversity = category_diversity(project.categories)
    category_factor = float(project.category_influence_factor) * (0.9 + 0.2 * diversity)
    in_store_conversion = min(
        1.0, max(0.0, float(project.conversion_rate)) * category_factor
    )

    # Tier 3: order conversion from price sensitivity and platform subsidy
    subsidy = min(MAX_SUBSIDY_RATE, max(0.0, float(project.platform_subsidy_rate)))
    base_price = float(project.avg_item_price)
    customer_price = base_price * (1.0 - subsidy)
    if base_price > 0:
        # constant-elasticity demand: %dQ = -elasticity * %dP
        demand_multiplier = (customer_price / base_price) ** (-float(project.price_elasticity))
    else:
        demand_multiplier = 1.0
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    predicted = exposure * in_store_conversion * order_conversion
    curves, weekly_profile, components = _curves(predicted, profile)

    return {
        "exposure": round(exposure, 2),
        "location_factor": profile["exposure"],
        "in_store_conversion": round(in_store_conversion, 4),
        "category_factor": round(category_factor, 4),
        "category_diversity": round(diversity, 4),
        "order_conversion": round(order_conversion, 4),
        "platform_subsidy_rate": subsidy,
        "customer_unit_price": round(customer_price, 2),
        "demand_multiplier": round(demand_multiplier, 4),
        "predicted_daily_orders": predicted,
        "period_order_curves": curves,
        "weekly_profile": weekly_profile,
        "stl_components": components,
    }
