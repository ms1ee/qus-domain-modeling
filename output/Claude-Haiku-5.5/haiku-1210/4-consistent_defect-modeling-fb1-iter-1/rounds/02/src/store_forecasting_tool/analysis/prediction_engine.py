"""Order volume forecasting engine.

Forecast chain:
    exposure rate (location factors)
      -> in-store conversion rate (category match)
      -> order conversion rate (platform subsidy / price elasticity)
Weekly fluctuation curves are produced by a simplified STL-style decomposition
(moving-average trend, cycle-subseries seasonal estimation, remainder).
"""

from __future__ import annotations

import math
from statistics import mean
from typing import Dict, List, Sequence, Tuple

from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.00,
    "tourist": 0.95,
    "transit": 0.92,
    "office": 0.90,
    "mixed": 0.90,
    "university": 0.85,
    "residential": 0.80,
}
DEFAULT_LOCATION_FACTOR = 0.85
TIER_ONE_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
TIER_ONE_CITY_BONUS = 1.05

BASE_ORDER_CONVERSION = 0.60
MAX_ORDER_CONVERSION = 0.95
IDEAL_MAIN_CATEGORY_SHARE = 0.45

# Synthetic reference weekly demand pattern, Monday..Sunday.
WEEKLY_SEASONALITY_PATTERN = (0.92, 0.90, 0.95, 1.00, 1.18, 1.30, 1.15)
HISTORY_WEEKS = 8
HOLIDAY_UPLIFT = 1.35
SEASONAL_PERIOD = 7


def location_exposure_factor(project: Project) -> float:
    """Location-based exposure factor (business district type and city tier)."""
    district = project.business_circle_type.strip().lower()
    base = LOCATION_EXPOSURE_FACTORS.get(district, DEFAULT_LOCATION_FACTOR)
    city_bonus = TIER_ONE_CITY_BONUS if project.city.strip().lower() in TIER_ONE_CITIES else 1.0
    return base * city_bonus


def exposure_rate(project: Project) -> float:
    return min(1.0, location_exposure_factor(project))


def category_match_factor(project: Project) -> float:
    """Category match factor: the closer the main category share is to the ideal, the higher."""
    shares = project.normalized_categories()
    if not shares:
        return 0.6
    main_share = max(shares.values())
    match = 1.0 - 0.8 * abs(main_share - IDEAL_MAIN_CATEGORY_SHARE)
    return max(0.6, min(1.1, match))


def in_store_conversion_rate(project: Project, match_factor: float) -> float:
    rate = project.conversion_rate * match_factor * project.category_influence
    return max(0.0, min(1.0, rate))


def subsidy_price_and_volume(project: Project) -> Tuple[float, float]:
    """Return (customer unit price after subsidy, volume multiplier from price elasticity).

    Price change: -subsidy_rate; quantity change: -elasticity * price change.
    """
    customer_price = project.avg_item_price * (1.0 - project.subsidy_rate)
    volume_multiplier = 1.0 + project.price_elasticity * project.subsidy_rate
    return customer_price, volume_multiplier


def order_conversion_rate(volume_multiplier: float) -> float:
    return min(MAX_ORDER_CONVERSION, BASE_ORDER_CONVERSION * volume_multiplier)


def synthesize_order_history(base_orders: float, weeks: int = HISTORY_WEEKS) -> List[float]:
    """Build a deterministic synthetic daily order history (starts on a Monday)."""
    series: List[float] = []
    for week in range(weeks):
        trend = 1.0 + 0.01 * week
        for day in range(7):
            wobble = 1.0 + 0.03 * math.sin(0.9 * week * 7 + day)
            series.append(base_orders * trend * WEEKLY_SEASONALITY_PATTERN[day] * wobble)
    return series


def stl_decompose(series: Sequence[float], period: int = SEASONAL_PERIOD) -> Dict[str, List[float]]:
    """STL-style multiplicative decomposition.

    trend: centered moving average over one period
    seasonal: per-position average of detrended values, normalized to mean 1
    residual: series / (trend * seasonal)
    """
    n = len(series)
    if n < 2 * period:
        raise ValueError("series must contain at least two full periods")
    half = period // 2

    trend: List[float] = [float("nan")] * n
    for i in range(half, n - half):
        trend[i] = mean(series[i - half: i + half + 1])
    first_valid = trend[half]
    last_valid = trend[n - half - 1]
    for i in range(n):
        if math.isnan(trend[i]):
            trend[i] = first_valid if i < half else last_valid

    ratios = [series[i] / trend[i] if trend[i] else 1.0 for i in range(n)]
    raw_seasonal = [mean(ratios[p::period]) for p in range(period)]
    average = mean(raw_seasonal)
    seasonal = [s / average for s in raw_seasonal]

    residual = [
        series[i] / (trend[i] * seasonal[i % period]) if trend[i] * seasonal[i % period] else 1.0
        for i in range(n)
    ]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_fluctuation_indices(seasonal: Sequence[float]) -> Dict[str, List[float]]:
    """Map seasonal indices (Mon..Sun) to weekday / weekend / holiday curves."""
    weekday = list(seasonal[0:5])
    weekend = list(seasonal[5:7])
    mean_index = mean(seasonal)
    holiday = [
        seasonal[5] * HOLIDAY_UPLIFT,
        seasonal[6] * HOLIDAY_UPLIFT,
        mean_index * HOLIDAY_UPLIFT,
    ]
    return {
        "weekday": [round(v, 4) for v in weekday],
        "weekend": [round(v, 4) for v in weekend],
        "holiday": [round(v, 4) for v in holiday],
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and fluctuation curves for a project."""
    exposure = exposure_rate(project)
    exposed_customers = project.daily_customers * exposure

    match = category_match_factor(project)
    in_store_rate = in_store_conversion_rate(project, match)
    in_store_visitors = exposed_customers * in_store_rate

    customer_price, volume_multiplier = subsidy_price_and_volume(project)
    order_rate = order_conversion_rate(volume_multiplier)

    average_orders = in_store_visitors * order_rate

    history = synthesize_order_history(average_orders)
    decomposition = stl_decompose(history)
    seasonal = decomposition["seasonal"]
    indices = build_fluctuation_indices(seasonal)
    period_orders = {
        period: [round(average_orders * v, 2) for v in values]
        for period, values in indices.items()
    }
    weekly_orders = [round(average_orders * s, 2) for s in seasonal]

    return {
        "exposure_rate": exposure,
        "exposed_customers": exposed_customers,
        "category_match_factor": match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "average_daily_orders": average_orders,
        "customer_unit_price": customer_price,
        "list_unit_price": project.avg_item_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "volume_multiplier": volume_multiplier,
        "category_influence": project.category_influence,
        "seasonal_indices": [round(s, 4) for s in seasonal],
        "fluctuation_curves": indices,
        "period_daily_orders": period_orders,
        "weekly_daily_orders": weekly_orders,
    }
