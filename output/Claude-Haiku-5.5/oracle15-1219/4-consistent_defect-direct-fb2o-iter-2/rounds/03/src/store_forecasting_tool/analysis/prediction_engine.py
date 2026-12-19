"""Order volume forecasting engine.

Two-tier conversion chain:
    exposure (location factor x passing traffic)
      -> in-store conversion (base conversion x category match x category influence)
      -> order conversion (benchmark x price sensitivity under platform subsidy)
Daily orders are then decomposed with an STL-style time series decomposition
(trend + weekly seasonality + residual) to obtain weekday, weekend and holiday curves.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from ..core.project_models import Project

BUSINESS_CIRCLE_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "transport_hub": 1.25,
    "office": 1.15,
    "tourist": 1.15,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 1.00,
    "community": 0.95,
}

# Benchmark category composition (main dish / side dish / beverage & dessert).
CATEGORY_BENCHMARK_MIX: Dict[str, float] = {
    "main_dish": 0.50,
    "side_dish": 0.30,
    "beverage_dessert": 0.20,
}

ORDER_CONVERSION_BENCHMARK = 0.90
WEEKLY_PATTERN = (0.90, 0.90, 0.95, 1.00, 1.10, 1.25, 1.20)  # Mon..Sun reference demand
HOLIDAY_UPLIFT = 1.30
SERIES_WEEKS = 8
HOLIDAY_INDICES = frozenset({35, 36, 37})  # three-day holiday in week six of the reference series
STL_PERIOD = 7


def normalize_key(text: str) -> str:
    return "_".join(str(text).strip().lower().replace("-", " ").split())


def location_factor(business_circle_type: str) -> float:
    return BUSINESS_CIRCLE_FACTORS.get(normalize_key(business_circle_type), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Similarity (0..1) between the project category mix and the benchmark mix."""
    if not categories:
        return 0.5
    total = sum(categories.values())
    if total <= 0:
        return 0.5
    mix = {k: v / total for k, v in categories.items()}
    keys = set(mix) | set(CATEGORY_BENCHMARK_MIX)
    distance = 0.5 * sum(abs(mix.get(k, 0.0) - CATEGORY_BENCHMARK_MIX.get(k, 0.0)) for k in keys)
    return max(0.0, min(1.0, 1.0 - distance))


def category_multiplier(categories: Dict[str, float]) -> float:
    """Map category match score to a conversion multiplier in [0.8, 1.2]."""
    return 0.8 + 0.4 * category_match_score(categories)


def price_factor(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand multiplier from a platform subsidy lowering the customer unit price."""
    subsidy = min(max(subsidy_rate, 0.0), 0.95)
    return (1.0 - subsidy) ** (-price_elasticity)


def effective_price(project: Project) -> float:
    """Customer unit price after platform subsidy."""
    subsidy = min(max(project.subsidy_rate, 0.0), 0.95)
    return project.avg_item_price * (1.0 - subsidy)


def _centered_moving_average(values: List[float], window: int) -> List[float]:
    if len(values) < window:
        raise ValueError("Series is too short for the moving average window.")
    half = window // 2
    n = len(values)
    out: List[Optional[float]] = [None] * n
    for i in range(half, n - half):
        out[i] = sum(values[i - half: i + half + 1]) / window
    first = next(v for v in out if v is not None)
    last = next(v for v in reversed(out) if v is not None)
    result: List[float] = []
    for i, value in enumerate(out):
        if value is None:
            value = first if i < half else last
        result.append(value)
    return result


def stl_decompose(values: List[float], period: int = STL_PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """STL-style multiplicative decomposition: trend, periodic seasonal index and residual."""
    n = len(values)
    if n < 2 * period:
        raise ValueError("At least two full seasonal periods are required.")
    seasonal = [1.0] * n
    pos_index = [1.0] * period
    trend = list(values)
    for _ in range(iterations):
        deseasonalized = [v / s for v, s in zip(values, seasonal)]
        trend = _centered_moving_average(deseasonalized, period)
        detrended = [v / t for v, t in zip(values, trend)]
        pos_sum = [0.0] * period
        pos_count = [0] * period
        for i, value in enumerate(detrended):
            pos_sum[i % period] += value
            pos_count[i % period] += 1
        pos_mean = [pos_sum[p] / pos_count[p] for p in range(period)]
        norm = sum(pos_mean) / period
        pos_index = [m / norm for m in pos_mean]
        seasonal = [pos_index[i % period] for i in range(n)]
    residual = [v / (t * s) for v, t, s in zip(values, trend, seasonal)]
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "seasonal_index": pos_index,
    }


def _reference_series() -> List[float]:
    series = []
    for t in range(SERIES_WEEKS * 7):
        factor = WEEKLY_PATTERN[t % 7]
        if t in HOLIDAY_INDICES:
            factor *= HOLIDAY_UPLIFT
        series.append(factor)
    return series


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and the weekday/weekend/holiday fluctuation curves."""
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    cat_score = category_match_score(project.categories)
    cat_mult = category_multiplier(project.categories)
    in_store_conversion = min(
        1.0, max(0.0, project.conversion_rate * cat_mult * project.category_influence)
    )

    pf = price_factor(project.subsidy_rate, project.price_elasticity)
    order_conversion = min(1.0, ORDER_CONVERSION_BENCHMARK * pf)

    base_orders = exposure * in_store_conversion * order_conversion

    decomposition = stl_decompose(_reference_series())
    index = decomposition["seasonal_index"]
    weekday_factor = sum(index[0:5]) / 5.0
    weekend_factor = sum(index[5:7]) / 2.0
    holiday_residuals = [
        decomposition["residual"][i] for i in sorted(HOLIDAY_INDICES) if i < len(decomposition["residual"])
    ]
    holiday_factor = sum(holiday_residuals) / len(holiday_residuals) if holiday_residuals else HOLIDAY_UPLIFT

    predicted = base_orders * (sum(index) / len(index))

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match_score": cat_score,
        "category_multiplier": cat_mult,
        "category_influence": project.category_influence,
        "in_store_conversion": in_store_conversion,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "price_factor": pf,
        "effective_price": effective_price(project),
        "order_conversion": order_conversion,
        "base_daily_orders": base_orders,
        "predicted_daily_orders": predicted,
        "weekday_orders": base_orders * weekday_factor,
        "weekend_orders": base_orders * weekend_factor,
        "holiday_orders": base_orders * holiday_factor,
        "weekly_seasonal_index": list(index),
        "weekday_factor": weekday_factor,
        "weekend_factor": weekend_factor,
        "holiday_factor": holiday_factor,
    }
