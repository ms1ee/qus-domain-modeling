"""Order volume forecasting engine.

Conversion chain: exposure (location factor) -> in-store conversion (category
match) -> order conversion (price sensitivity to platform subsidy). Time-period
volume curves are produced with a simplified STL decomposition.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Sequence

from ..core.project_models import DEFAULT_PRICE_ELASTICITY, DEFAULT_SUBSIDY_RATE

LOCATION_FACTORS = (
    ("transit", 1.25),
    ("station", 1.25),
    ("mall", 1.20),
    ("tourist", 1.15),
    ("commercial", 1.15),
    ("office", 1.10),
    ("campus", 1.00),
    ("school", 1.00),
    ("residential", 0.85),
)

BASE_ORDER_CONVERSION = 0.80
WEEKDAY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.15, 1.30, 1.25)  # Monday .. Sunday
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_CYCLE = 42
HOLIDAY_OFFSETS = (0, 1, 2)
HISTORY_WEEKS = 12
PERIOD = 7
FORECAST_WEEKS = 4
RANDOM_SEED = 20240101
DECOMPOSITION_METHOD = "STL (simplified additive decomposition)"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def is_holiday(day_index: int) -> bool:
    """Deterministic holiday calendar used by the synthetic history."""
    return day_index % HOLIDAY_CYCLE in HOLIDAY_OFFSETS


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = str(business_circle_type).lower()
    for keyword, factor in LOCATION_FACTORS:
        if keyword in text:
            return factor
    return 1.0


def category_match_factor(project) -> float:
    """Weighted average of category influence factors (default 1.0)."""
    categories = getattr(project, "categories", {}) or {}
    influence = getattr(project, "category_influence", {}) or {}
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(ratio * float(influence.get(name, 1.0)) for name, ratio in categories.items())
    return weighted / total


def _moving_average(values: Sequence[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    result = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        result.append(sum(values[lo:hi]) / (hi - lo))
    return result


def stl_decompose(series: Sequence[float], period: int = PERIOD, inner_iterations: int = 2) -> Dict[str, List[float]]:
    """Simplified STL decomposition (additive, loess-like smoothing via moving averages).

    Returns the trend, seasonal and residual components of ``series``.
    """
    values = [float(v) for v in series]
    n = len(values)
    if period < 2 or n < 2 * period:
        raise ValueError("series is too short for the requested period")

    trend = _moving_average(values, period)
    seasonal = [0.0] * n
    for _ in range(inner_iterations):
        detrended = [v - t for v, t in zip(values, trend)]
        profile = []
        for phase in range(period):
            phase_values = detrended[phase::period]
            profile.append(_mean(phase_values))
        centre = _mean(profile)
        profile = [p - centre for p in profile]
        seasonal = [profile[i % period] for i in range(n)]
        deseasoned = [v - s for v, s in zip(values, seasonal)]
        trend = _moving_average(deseasoned, period)

    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _simulate_history(base_orders: float) -> List[float]:
    """Generate a deterministic synthetic daily order history for STL analysis."""
    rng = random.Random(RANDOM_SEED)
    history: List[float] = []
    for day in range(HISTORY_WEEKS * 7):
        value = base_orders * WEEKDAY_PATTERN[day % 7]
        if is_holiday(day):
            value *= HOLIDAY_MULTIPLIER
        value *= 1.0 + 0.001 * day
        value *= max(0.5, 1.0 + rng.gauss(0.0, 0.03))
        history.append(value)
    return history


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and time-period volume curves for a project."""
    subsidy = float(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))

    # Tier 1: exposure predicted from location factors.
    exposure = max(0.0, float(project.daily_customers)) * location_factor(project.business_circle_type)

    # Tier 2a: in-store conversion adjusted by category match.
    category_factor = category_match_factor(project)
    in_store_rate = _clamp(float(project.conversion_rate) * category_factor, 0.0, 1.0)

    # Tier 2b: order conversion driven by price sensitivity to the platform subsidy.
    price_factor = 1.0 + elasticity * subsidy
    order_rate = _clamp(BASE_ORDER_CONVERSION * price_factor, 0.0, 1.0)

    average_daily_orders = max(0.0, exposure * in_store_rate * order_rate)
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    # Time-period volume curves via STL decomposition of a synthetic history.
    history = _simulate_history(average_daily_orders)
    decomposition = stl_decompose(history, PERIOD)
    overall_mean = _mean(history)

    groups: Dict[str, List[float]] = {"weekday": [], "weekend": [], "holiday": []}
    for day, value in enumerate(history):
        if is_holiday(day):
            groups["holiday"].append(value)
        elif day % 7 < 5:
            groups["weekday"].append(value)
        else:
            groups["weekend"].append(value)

    trend = decomposition["trend"]
    trend_mean = _mean(trend)
    slope = (trend[-1] - trend[0]) / (len(trend) - 1) / trend_mean if trend_mean > 0 else 0.0

    volume_curves = {}
    for period_type, values in groups.items():
        index = (_mean(values) / overall_mean) if values and overall_mean > 0 else 1.0
        data_points = [
            round(max(0.0, average_daily_orders * index * (1.0 + slope * PERIOD * (week + 1))), 4)
            for week in range(FORECAST_WEEKS)
        ]
        volume_curves[period_type] = {
            "decomposition_method": DECOMPOSITION_METHOD,
            "index": round(index, 4),
            "data_points": data_points,
        }

    seasonal_profile = [round(decomposition["seasonal"][d], 4) for d in range(PERIOD)]

    return {
        "exposure": exposure,
        "category_match_factor": category_factor,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "customer_unit_price": customer_unit_price,
        "average_daily_orders": average_daily_orders,
        "seasonal_profile": seasonal_profile,
        "volume_curves": volume_curves,
        "decomposition_method": DECOMPOSITION_METHOD,
    }
