"""Order volume forecasting engine.

Model chain:
    exposure (daily customer flow x location factor)
      -> in-store conversion (base rate x category diversity x category influence)
      -> order conversion (base conversion x price-elasticity demand effect of subsidy)
    predicted daily orders = exposure x in-store conversion x order conversion

Time-series fluctuation curves are obtained by decomposing a synthetic 8-week daily
series (weekly pattern + holidays + trend + noise) with an additive STL-style
decomposition (iterative cycle-subseries smoothing and centred moving-average trend).
"""

from __future__ import annotations

import math
import random
from typing import Dict, Iterable, List, Tuple

from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport": 1.35,
    "commercial": 1.30,
    "tourist": 1.25,
    "university": 1.20,
    "office": 1.10,
    "community": 0.95,
    "residential": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_IN_STORE_RATE = 0.50
IN_STORE_BASE_WEIGHT = 0.85
IN_STORE_DIVERSITY_WEIGHT = 0.30

SERIES_PERIOD = 7
SERIES_DAYS = 56
HOLIDAY_DAYS = frozenset({14, 15, 16, 42, 43, 44})
HOLIDAY_MULTIPLIER = 1.35
# Monday .. Sunday multipliers for the synthetic series.
WEEKLY_PROFILE = (1.00, 1.00, 1.00, 1.00, 1.10, 1.25, 1.20)
DAY_TYPES = ("weekday", "weekend", "holiday")


def _mean(values: Iterable[float]) -> float:
    vals = list(values)
    return sum(vals) / len(vals) if vals else 0.0


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_shares(categories: Dict[str, float]) -> Dict[str, float]:
    """Normalise category ratios so that they sum to 1."""
    if not categories:
        return {}
    cleaned = {str(k): max(0.0, float(v)) for k, v in categories.items()}
    total = sum(cleaned.values())
    if total <= 0:
        return {k: 1.0 / len(cleaned) for k in cleaned}
    return {k: v / total for k, v in cleaned.items()}


def category_diversity(shares: Dict[str, float]) -> float:
    """Normalised Shannon entropy of the category mix, in [0, 1]."""
    n = len(shares)
    if n <= 1:
        return 0.0
    entropy = -sum(p * math.log(p) for p in shares.values() if p > 0)
    return _clamp(entropy / math.log(n))


def _synthetic_daily_series(base_orders: float) -> Tuple[List[float], List[str]]:
    rng = random.Random(20240101)
    series: List[float] = []
    day_types: List[str] = []
    for day in range(SERIES_DAYS):
        if day in HOLIDAY_DAYS:
            multiplier = HOLIDAY_MULTIPLIER
            day_type = "holiday"
        else:
            dow = day % SERIES_PERIOD
            multiplier = WEEKLY_PROFILE[dow]
            day_type = "weekend" if dow >= 5 else "weekday"
        trend = 1.0 + 0.002 * day
        noise = max(0.5, 1.0 + rng.gauss(0.0, 0.02))
        series.append(base_orders * multiplier * trend * noise)
        day_types.append(day_type)
    return series, day_types


def _centered_moving_average(values: List[float], window: int) -> List[float]:
    half = window // 2
    n = len(values)
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        out.append(_mean(values[lo:hi]))
    return out


def stl_decompose(series: List[float], period: int = SERIES_PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """Additive STL-style decomposition (trend, seasonal, residual).

    The seasonal component is obtained by averaging each cycle-subseries of the
    detrended data; the trend is a centred moving average of the deseasonalised data.
    """
    n = len(series)
    trend = [_mean(series)] * n
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [s - t for s, t in zip(series, trend)]
        cycle = [0.0] * n
        for phase in range(period):
            indices = list(range(phase, n, period))
            level = _mean(detrended[i] for i in indices)
            for i in indices:
                cycle[i] = level
        centre = _mean(cycle[:period])
        seasonal = [c - centre for c in cycle]
        deseasonalised = [s - se for s, se in zip(series, seasonal)]
        trend = _centered_moving_average(deseasonalised, period)
    residual = [s - t - se for s, t, se in zip(series, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _fluctuation_curves(base: float, series: List[float], day_types: List[str],
                        stl: Dict[str, List[float]]) -> Dict[str, float]:
    """Average daily orders for weekday, weekend and holiday periods."""
    trend = stl["trend"]
    ratios = [s / t if t > 0 else 0.0 for s, t in zip(series, trend)]

    by_dow: Dict[int, List[float]] = {d: [] for d in range(SERIES_PERIOD)}
    for i, (ratio, day_type) in enumerate(zip(ratios, day_types)):
        if day_type != "holiday":
            by_dow[i % SERIES_PERIOD].append(ratio)
    dow_index = [_mean(by_dow[d]) for d in range(SERIES_PERIOD)]
    avg_dow = _mean(dow_index)
    normalised = [d / avg_dow for d in dow_index] if avg_dow > 0 else [1.0] * SERIES_PERIOD

    holiday_ratios = [r for r, t in zip(ratios, day_types) if t == "holiday"]
    normal_ratios = [r for r, t in zip(ratios, day_types) if t != "holiday"]
    normal_mean = _mean(normal_ratios)
    holiday_index = (
        _mean(holiday_ratios) / normal_mean if holiday_ratios and normal_mean > 0 else 1.0
    )
    return {
        "weekday": base * _mean(normalised[:5]),
        "weekend": base * _mean(normalised[5:]),
        "holiday": base * holiday_index,
    }


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Forecast average daily orders and the customer unit price.

    Returns a dictionary with the intermediate chain values, the predicted daily
    orders, the customer unit price after subsidy, and the fluctuation curves.
    """
    subsidy = _clamp(float(project.subsidy_rate), 0.0, 1.0)
    elasticity = max(0.0, float(project.price_elasticity))
    influence = max(0.0, float(project.category_influence))

    # Step 1: exposure based on location factors.
    exposure_factor = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * exposure_factor

    # Step 2: in-store conversion based on category match (diversity).
    shares = category_shares(project.categories)
    diversity = category_diversity(shares)
    in_store = _clamp(
        BASE_IN_STORE_RATE
        * (IN_STORE_BASE_WEIGHT + IN_STORE_DIVERSITY_WEIGHT * diversity)
        * influence
    )

    # Step 3: order conversion based on price sensitivity.
    # Price change = -subsidy; demand change = elasticity * (% price change) inverted.
    demand_change = elasticity * subsidy
    order_conversion = _clamp(float(project.conversion_rate) * (1.0 + demand_change))

    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    predicted = exposure * in_store * order_conversion

    series, day_types = _synthetic_daily_series(predicted)
    stl = stl_decompose(series)
    curves = _fluctuation_curves(predicted, series, day_types, stl)
    seasonal_week = stl["seasonal"][:SERIES_PERIOD]

    return {
        "location_factor": exposure_factor,
        "exposure": exposure,
        "category_shares": shares,
        "category_diversity": diversity,
        "in_store_conversion": in_store,
        "order_conversion": order_conversion,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "demand_change": demand_change,
        "list_item_price": float(project.avg_item_price),
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": predicted,
        "fluctuation_curves": curves,
        "stl_components": {
            "trend_mean": _mean(stl["trend"]),
            "seasonal_amplitude": (max(seasonal_week) - min(seasonal_week)) if seasonal_week else 0.0,
        },
    }
