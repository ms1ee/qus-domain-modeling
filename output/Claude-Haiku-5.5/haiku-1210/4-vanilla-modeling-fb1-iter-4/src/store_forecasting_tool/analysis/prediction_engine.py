"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor)  ->  in-store conversion (category match)
    ->  order conversion (platform subsidy and price elasticity)

Weekly fluctuation curves are produced with an STL-style (multiplicative, period 7)
decomposition of a synthetic 8-week daily series that includes holiday blocks.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "tourist": 1.25,
    "university": 1.15,
    "office": 1.10,
    "mixed": 1.00,
    "residential": 0.90,
}

CATEGORY_AFFINITY: Dict[str, float] = {
    "set": 1.10,
    "main": 1.10,
    "rice": 1.05,
    "noodle": 1.05,
    "drink": 1.00,
    "beverage": 1.00,
    "dessert": 0.98,
    "snack": 0.95,
    "side": 0.95,
}

BASE_ORDER_CONVERSION_RATE = 0.60
WEEK_PATTERN = [0.92, 0.92, 0.92, 0.95, 1.05, 1.20, 1.20]  # Monday .. Sunday
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_BLOCK_DAYS = 3
SERIES_WEEKS = 8
STL_PERIOD = 7
STL_METHOD = "STL-style multiplicative decomposition (period=7)"
EPS = 1e-9


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: Optional[str]) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, 1.0)


def _category_affinity(name: str) -> float:
    lowered = name.lower()
    for keyword, value in CATEGORY_AFFINITY.items():
        if keyword in lowered:
            return value
    return 1.0


def category_match_score(categories: Dict[str, float], influence_factor: float) -> float:
    """Proportion-weighted category affinity, scaled by the category influence factor."""
    if not categories:
        return influence_factor
    total = sum(max(0.0, float(v)) for v in categories.values())
    if total <= 0:
        return influence_factor
    weighted = sum(max(0.0, float(v)) * _category_affinity(str(k)) for k, v in categories.items())
    return (weighted / total) * influence_factor


def order_conversion_rate(project: Project) -> Tuple[float, float]:
    """Order conversion driven by platform subsidy and price elasticity.

    The subsidy lowers the customer unit price by subsidy_rate; demand responds with
    uplift = elasticity * subsidy_rate.
    Returns (order_conversion_rate, demand_uplift).
    """
    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, 1.0)
    uplift = float(project.price_elasticity) * subsidy
    return _clamp(BASE_ORDER_CONVERSION_RATE * (1.0 + uplift), 0.0, 1.0), uplift


def build_daily_series(base_orders: float) -> Tuple[List[float], List[bool]]:
    """Synthetic daily order series with weekly pattern and recurring holiday blocks."""
    days = SERIES_WEEKS * STL_PERIOD
    values: List[float] = []
    holiday_mask: List[bool] = []
    for i in range(days):
        is_holiday = (i % HOLIDAY_CYCLE_DAYS) < HOLIDAY_BLOCK_DAYS
        multiplier = HOLIDAY_MULTIPLIER if is_holiday else 1.0
        values.append(base_orders * WEEK_PATTERN[i % STL_PERIOD] * multiplier)
        holiday_mask.append(is_holiday)
    return values, holiday_mask


def stl_decompose(
    values: Sequence[float],
    period: int = STL_PERIOD,
    holiday_mask: Optional[Sequence[bool]] = None,
) -> Dict[str, Any]:
    """STL-style decomposition: centred moving-average trend, periodic seasonal profile, residual.

    The seasonal profile is estimated from non-holiday observations and normalised to mean 1.
    """
    series = [float(v) for v in values]
    n = len(series)
    if n == 0:
        return {"method": STL_METHOD, "trend": [], "seasonal": [1.0] * period, "residual": []}

    mask = [bool(m) for m in holiday_mask] if holiday_mask is not None else [False] * n
    rolled = pd.Series(series).rolling(window=period, center=True, min_periods=period).mean()
    rolled = rolled.bfill().ffill()
    fallback = sum(series) / n
    trend = [float(v) if pd.notna(v) else fallback for v in rolled.tolist()]

    sums = [0.0] * period
    counts = [0] * period
    for i, (y, t) in enumerate(zip(series, trend)):
        if mask[i] or t <= EPS:
            continue
        sums[i % period] += y / t
        counts[i % period] += 1
    raw = [sums[p] / counts[p] if counts[p] else 1.0 for p in range(period)]
    mean_raw = sum(raw) / period
    seasonal = [r / mean_raw for r in raw] if mean_raw > EPS else [1.0] * period

    residual: List[float] = []
    for i, (y, t) in enumerate(zip(series, trend)):
        denom = t * seasonal[i % period]
        residual.append(y / denom if denom > EPS else 1.0)

    return {
        "method": STL_METHOD,
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
    }


def _holiday_factor(series: Sequence[float], profile: Sequence[float], holiday_mask: Sequence[bool]) -> float:
    normal_levels: List[float] = []
    holiday_levels: List[float] = []
    for i, value in enumerate(series):
        p = profile[i % STL_PERIOD]
        if p <= EPS:
            continue
        level = value / p
        (holiday_levels if holiday_mask[i] else normal_levels).append(level)
    if not normal_levels or not holiday_levels:
        return 1.0
    normal_mean = sum(normal_levels) / len(normal_levels)
    if normal_mean <= EPS:
        return 1.0
    return (sum(holiday_levels) / len(holiday_levels)) / normal_mean


def build_volume_curves(base: float, profile: Sequence[float], holiday_factor: float) -> Dict[str, List[float]]:
    """Order volume fluctuation curves for weekday, weekend and holiday periods."""
    return {
        "weekday": [round(base * profile[d], 4) for d in range(0, 5)],
        "weekend": [round(base * profile[d], 4) for d in (5, 6)],
        "holiday": [round(base * profile[d] * holiday_factor, 4) for d in range(0, 3)],
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast average daily orders and volume fluctuation curves for a project."""
    location = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location

    match_score = category_match_score(project.categories, float(project.category_influence_factor))
    in_store_rate = _clamp(float(project.conversion_rate) * match_score, 0.0, 1.0)

    order_rate, demand_uplift = order_conversion_rate(project)
    subsidy = _clamp(float(project.platform_subsidy_rate), 0.0, 1.0)
    adjusted_price = float(project.avg_item_price) * (1.0 - subsidy)

    visits = exposure * in_store_rate
    average_daily_orders = visits * order_rate

    series, holiday_mask = build_daily_series(average_daily_orders)
    decomposition = stl_decompose(series, STL_PERIOD, holiday_mask)
    profile = decomposition["seasonal"]
    holiday_factor = _holiday_factor(series, profile, holiday_mask)
    curves = build_volume_curves(average_daily_orders, profile, holiday_factor)

    return {
        "exposure": round(exposure, 4),
        "location_factor": location,
        "category_match_score": round(match_score, 6),
        "category_influence_factor": float(project.category_influence_factor),
        "in_store_conversion_rate": round(in_store_rate, 6),
        "visits_per_day": round(visits, 4),
        "order_conversion_rate": round(order_rate, 6),
        "platform_subsidy_rate": subsidy,
        "price_elasticity": float(project.price_elasticity),
        "demand_uplift": round(demand_uplift, 6),
        "adjusted_unit_price": round(adjusted_price, 4),
        "average_daily_orders": round(average_daily_orders, 4),
        "holiday_factor": round(holiday_factor, 6),
        "decomposition_method": decomposition["method"],
        "weekly_profile": [round(p, 6) for p in profile],
        "day_names": list(DAY_NAMES),
        "volume_curves": curves,
    }
