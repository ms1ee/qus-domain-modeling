"""Three-tier order volume forecasting with STL-style time series decomposition.

Prediction chain:
    exposure (location factor)  ->  in-store conversion (category match)
    ->  order conversion (price sensitivity to platform subsidy)

Time series: a synthetic 8-week daily demand series is generated from the predicted
average and decomposed with an STL-style procedure (centred moving-average trend,
cycle-subseries seasonal estimate per weekday, multiplicative remainder). The seasonal
factors give weekday, weekend and holiday order curves.
"""
from __future__ import annotations

import math
from typing import Any, Dict

import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 0.90,
    "tourist": 1.25,
    "transport hub": 1.30,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_IN_STORE_RATE = 0.35
HOLIDAY_UPLIFT = 1.30
WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKLY_DEMAND_PATTERN = [0.88, 0.90, 0.92, 0.95, 1.10, 1.28, 1.25]
SERIES_WEEKS = 8
SEASONAL_PERIOD = 7


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def get_location_factor(business_circle_type: str) -> float:
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def predict_exposure(project: Project) -> float:
    """Tier 1: exposure predicted from daily passing customers and location factor."""
    return max(float(project.daily_customers), 0.0) * get_location_factor(
        project.business_circle_type
    )


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0.9, 1.1] based on category diversity (1 - HHI)."""
    values = [max(float(v), 0.0) for v in categories.values()]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return 0.9
    shares = [v / total for v in values]
    hhi = sum(s * s for s in shares)
    diversity = (1.0 - hhi) / (1.0 - 1.0 / len(values))
    return 0.9 + 0.2 * _clamp(diversity, 0.0, 1.0)


def predict_in_store_conversion(project: Project) -> float:
    """Tier 2: in-store conversion from category match and category influence factor."""
    rate = (
        BASE_IN_STORE_RATE
        * category_match_score(project.categories)
        * float(project.category_influence_factor)
    )
    return _clamp(rate, 0.0, 1.0)


def effective_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy."""
    return float(project.avg_item_price) * (1.0 - float(project.platform_subsidy_rate))


def predict_order_conversion(project: Project) -> float:
    """Tier 3: order conversion uplifted by price elasticity (%dQ = e * %dP)."""
    uplift = 1.0 + float(project.price_elasticity) * float(project.platform_subsidy_rate)
    return _clamp(float(project.conversion_rate) * uplift, 0.0, 1.0)


def build_synthetic_series(base_daily: float, weeks: int = SERIES_WEEKS) -> pd.Series:
    """Daily order series with weekly demand pattern and small deterministic irregularity."""
    dates = pd.date_range("2024-01-01", periods=weeks * 7, freq="D")  # a Monday
    values = []
    for i, day in enumerate(dates):
        pattern = WEEKLY_DEMAND_PATTERN[day.dayofweek]
        wobble = 1.0 + 0.03 * math.sin(i * 0.9)
        values.append(base_daily * pattern * wobble)
    return pd.Series(values, index=dates, name="orders")


def stl_style_decomposition(series: pd.Series, period: int = SEASONAL_PERIOD) -> Dict[str, Any]:
    """STL-style multiplicative decomposition (trend, seasonal, remainder).

    Trend: centred moving average over one period.
    Seasonal: mean detrended ratio per position in the cycle, normalised to mean 1.
    Remainder: series / (trend * seasonal).
    """
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    ratio = series / trend
    position = pd.Series(series.index.dayofweek, index=series.index)
    seasonal_raw = ratio.groupby(position).mean()
    seasonal = seasonal_raw / seasonal_raw.mean()
    seasonal_series = position.map(seasonal.to_dict()).astype(float)
    remainder = (series / (trend * seasonal_series)).fillna(0.0)
    return {
        "trend": trend,
        "seasonal": seasonal_series,
        "remainder": remainder,
        "seasonal_factors": seasonal,
    }


def _period_factors(seasonal_factors: pd.Series) -> Dict[str, float]:
    weekday = float(seasonal_factors[[0, 1, 2, 3]].mean())
    weekend = float(seasonal_factors[[5, 6]].mean())
    return {
        "weekday": weekday,
        "weekend": weekend,
        "holiday": weekend * HOLIDAY_UPLIFT,
    }


def predict_daily_orders(project: Project) -> dict:
    """Run the three-tier forecast and the time-period decomposition.

    Returns a dict including "predicted_daily_orders" (average daily orders), the
    "effective_avg_item_price" after subsidy, and weekday/weekend/holiday curves.
    """
    exposure = predict_exposure(project)
    in_store = predict_in_store_conversion(project)
    order_conv = predict_order_conversion(project)
    base = exposure * in_store * order_conv

    if base <= 0:
        factors = {"weekday": 1.0, "weekend": 1.0, "holiday": HOLIDAY_UPLIFT}
        weekly_curve = {label: 0.0 for label in WEEKDAY_LABELS}
        residual_std = 0.0
        seasonal_map = {label: 1.0 for label in WEEKDAY_LABELS}
    else:
        series = build_synthetic_series(base)
        decomposition = stl_style_decomposition(series)
        seasonal = decomposition["seasonal_factors"]
        factors = _period_factors(seasonal)
        weekly_curve = {
            label: round(base * float(seasonal[i]), 2)
            for i, label in enumerate(WEEKDAY_LABELS)
        }
        residual_std = float(decomposition["remainder"].std(ddof=0) or 0.0)
        seasonal_map = {
            label: round(float(seasonal[i]), 4) for i, label in enumerate(WEEKDAY_LABELS)
        }

    return {
        "exposure_count": round(exposure, 2),
        "location_factor": get_location_factor(project.business_circle_type),
        "category_match_score": round(category_match_score(project.categories), 4),
        "category_influence_factor": float(project.category_influence_factor),
        "in_store_conversion_rate": round(in_store, 4),
        "order_conversion_rate": round(order_conv, 4),
        "platform_subsidy_rate": float(project.platform_subsidy_rate),
        "price_elasticity": float(project.price_elasticity),
        "effective_avg_item_price": round(effective_unit_price(project), 4),
        "predicted_daily_orders": round(base, 4),
        "weekday_orders": round(base * factors["weekday"], 2),
        "weekend_orders": round(base * factors["weekend"], 2),
        "holiday_orders": round(base * factors["holiday"], 2),
        "weekly_curve": weekly_curve,
        "decomposition": {
            "seasonal_factors": seasonal_map,
            "residual_std": round(residual_std, 4),
            "method": "STL-style multiplicative decomposition",
        },
    }
