"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure prediction (location factors)
 -> in-store conversion rate (category match)
 -> order conversion rate (price sensitivity under platform subsidy)

Time fluctuation curves are produced with an STL-style decomposition
(rolling trend + day-of-week seasonality + residual) implemented with pandas.
"""

from __future__ import annotations

import math
import random
from datetime import date
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

DEFAULT_EXPOSURE_RATE = 0.25
EXPOSURE_RATE_BY_CIRCLE: Dict[str, float] = {
    "transport hub": 0.35,
    "commercial": 0.32,
    "business district": 0.32,
    "university": 0.30,
    "school": 0.30,
    "office": 0.28,
    "mixed": 0.27,
    "scenic": 0.25,
    "residential": 0.22,
}

BASE_IN_STORE_CONVERSION = 0.35
MAX_IN_STORE_CONVERSION = 0.90

WEEKDAY_PATTERN = {0: 0.92, 1: 0.90, 2: 0.92, 3: 0.95, 4: 1.08, 5: 1.18, 6: 1.12}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_DATES = {(1, 1), (5, 1), (5, 2), (5, 3), (10, 1), (10, 2), (10, 3), (12, 25)}
HISTORY_START = date(2024, 1, 1)
HISTORY_DAYS = 364
TREND_WINDOW = 7
NOISE_SEED = 20240101
NOISE_AMPLITUDE = 0.03


def estimate_exposure_rate(business_circle_type: str) -> float:
    """Estimate the exposure rate (share of passing customers who see the store)."""
    text = (business_circle_type or "").strip().lower()
    for key, rate in EXPOSURE_RATE_BY_CIRCLE.items():
        if key in text:
            return rate
    return DEFAULT_EXPOSURE_RATE


def category_match_factor(categories: Dict[str, float]) -> float:
    """Category match factor in [0.8, 1.2] based on the diversity of the category mix."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    if not values:
        return 1.0
    if len(values) == 1:
        return 0.9
    total = sum(values)
    probs = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probs)
    normalized = entropy / math.log(len(probs))
    return 0.8 + 0.4 * normalized


def demand_multiplier(original_price: float, adjusted_price: float, elasticity: float) -> float:
    """Demand multiplier from a price change using a constant-elasticity model."""
    if original_price <= 0 or adjusted_price <= 0:
        return 1.0
    return (adjusted_price / original_price) ** (-elasticity)


def _build_history(base_daily: float) -> pd.Series:
    """Generate a deterministic synthetic daily order history for one year."""
    rng = random.Random(NOISE_SEED)
    dates = pd.date_range(start=pd.Timestamp(HISTORY_START), periods=HISTORY_DAYS, freq="D")
    values: List[float] = []
    for ts in dates:
        weekday = WEEKDAY_PATTERN[int(ts.dayofweek)]
        holiday = HOLIDAY_MULTIPLIER if (ts.month, ts.day) in HOLIDAY_DATES else 1.0
        season = 1.0 + 0.05 * math.sin(2 * math.pi * ts.dayofyear / 365.0)
        noise = 1.0 + rng.uniform(-NOISE_AMPLITUDE, NOISE_AMPLITUDE)
        values.append(base_daily * weekday * holiday * season * noise)
    return pd.Series(values, index=dates, name="orders")


def decompose_order_series(series: pd.Series) -> Dict[str, Any]:
    """STL-style decomposition: rolling trend, day-of-week seasonality, residual."""
    trend = series.rolling(window=TREND_WINDOW, center=True, min_periods=1).mean()
    trend = trend.replace(0, np.nan).fillna(method="bfill").fillna(method="ffill")
    detrended = series / trend
    dow = pd.Series(series.index.dayofweek, index=series.index)
    seasonal_by_dow = detrended.groupby(dow).mean()
    seasonal_by_dow = seasonal_by_dow / seasonal_by_dow.mean()
    seasonal = dow.map(seasonal_by_dow).astype(float)
    residual = series / (trend * seasonal)
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_by_dow": seasonal_by_dow,
    }


def _build_volume_curves(predicted: float) -> Dict[str, Any]:
    series = _build_history(predicted if predicted > 0 else 1.0)
    scale = predicted / series.mean() if predicted > 0 else 0.0
    scaled = series * scale

    decomposition = decompose_order_series(scaled)
    residual = decomposition["residual"].replace([np.inf, -np.inf], np.nan).dropna()
    residual_std = float(residual.std(ddof=0)) if len(residual) else 0.0

    holiday_mask = pd.Series(
        [(ts.month, ts.day) in HOLIDAY_DATES for ts in scaled.index], index=scaled.index
    )
    weekend_mask = pd.Series(scaled.index.dayofweek >= 5, index=scaled.index)
    weekday_mask = (~weekend_mask) & (~holiday_mask)

    def _mean(mask: pd.Series) -> float:
        subset = scaled[mask]
        return float(subset.mean()) if len(subset) else 0.0

    volume_curves = {
        "weekday": _mean(weekday_mask),
        "weekend": _mean(weekend_mask),
        "holiday": _mean(holiday_mask),
    }

    by_dow = scaled.groupby(scaled.index.dayofweek).mean()
    fluctuation: List[Dict[str, Any]] = []
    for i, day_name in enumerate(DAY_NAMES):
        value = float(by_dow.get(i, 0.0))
        index_value = value / predicted if predicted > 0 else 0.0
        fluctuation.append(
            {
                "day": day_name,
                "average_orders": round(value, 2),
                "index": round(index_value, 4),
            }
        )

    return {
        "volume_curves": volume_curves,
        "fluctuation_data": fluctuation,
        "trend_mean": float(decomposition["trend"].mean()),
        "residual_std": residual_std,
    }


def predict_daily_orders_with(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Forecast daily orders with explicit simulation parameters."""
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("platform subsidy rate must be in [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price elasticity coefficient must be non-negative")
    if category_influence < 0:
        raise ValueError("category influence factor must be non-negative")

    original_price = float(project.avg_item_price)
    daily_customers = float(project.daily_customers)

    # Tier 1: exposure prediction from location factors
    exposure_rate = estimate_exposure_rate(project.business_circle_type)
    exposed_customers = daily_customers * exposure_rate

    # Tier 2: in-store conversion from category match
    category_factor = category_match_factor(project.categories)
    in_store_rate = min(BASE_IN_STORE_CONVERSION * category_factor, MAX_IN_STORE_CONVERSION)
    in_store_customers = exposed_customers * in_store_rate

    # Tier 3: order conversion adjusted by subsidy-driven price change
    adjusted_price = original_price * (1.0 - subsidy_rate)
    d_mult = demand_multiplier(original_price, adjusted_price, price_elasticity)
    order_rate = min(max(float(project.conversion_rate), 0.0) * d_mult, 1.0)

    predicted = in_store_customers * order_rate * category_influence
    predicted = max(predicted, 0.0)

    curves = _build_volume_curves(predicted)

    return {
        "predicted_daily_orders": float(predicted),
        "exposure_rate": exposure_rate,
        "exposed_customers": float(exposed_customers),
        "in_store_conversion_rate": float(in_store_rate),
        "in_store_customers": float(in_store_customers),
        "order_conversion_rate": float(order_rate),
        "category_match_factor": float(category_factor),
        "category_influence_factor": float(category_influence),
        "platform_subsidy_rate": float(subsidy_rate),
        "price_elasticity_coefficient": float(price_elasticity),
        "demand_multiplier": float(d_mult),
        "original_unit_price": original_price,
        "adjusted_unit_price": float(adjusted_price),
        "decomposition_method": "STL-style seasonal-trend decomposition "
        "(rolling trend + day-of-week seasonality + residual)",
        "volume_curves": curves["volume_curves"],
        "fluctuation_data": curves["fluctuation_data"],
        "trend_mean": curves["trend_mean"],
        "residual_std": curves["residual_std"],
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast daily orders using the default subsidy, elasticity and category influence."""
    return predict_daily_orders_with(project)
