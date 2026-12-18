"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy).
A simplified STL decomposition produces weekday / weekend / holiday fluctuation curves.
"""

from __future__ import annotations

import math

import pandas as pd

from ..core.project_models import BUSINESS_CIRCLE_FACTORS, Project

BASE_IN_STORE_RATE = 0.35
FORECAST_DAYS = 56
HOLIDAY_DAYS = frozenset({10, 11, 12, 38, 39, 40})  # day offsets from forecast start
HOLIDAY_BOOST = 1.40
WEEKDAY_PATTERN = (0.95, 0.95, 0.98, 1.00, 1.12, 1.30, 1.25)  # Monday .. Sunday
TREND_GROWTH = 0.002
STL_PERIOD = 7
STL_ITERATIONS = 3


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on business circle type."""
    return BUSINESS_CIRCLE_FACTORS.get(business_circle_type, 1.0)


def category_balance(categories: dict[str, float]) -> float:
    """Normalized Shannon entropy of category proportions in [0, 1]."""
    values = [v for v in categories.values() if v > 0]
    if len(values) <= 1:
        return 0.0
    total = sum(values)
    probs = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probs)
    return entropy / math.log(len(probs))


def stl_decompose(values: list[float], period: int = STL_PERIOD,
                  iterations: int = STL_ITERATIONS) -> dict[str, list[float]]:
    """Simplified STL decomposition (trend + seasonal + residual) using moving averages."""
    if period < 2:
        raise ValueError("period must be at least 2")
    series = pd.Series([float(v) for v in values])
    n = len(series)
    positions = [i % period for i in range(n)]
    trend = pd.Series([float(series.mean())] * n)
    seasonal = pd.Series([0.0] * n)
    for _ in range(max(1, iterations)):
        detrended = series - trend
        cycle_means = detrended.groupby(positions).mean()
        cycle_means = cycle_means - cycle_means.mean()
        seasonal = pd.Series([float(cycle_means.loc[p]) for p in positions])
        deseasonalized = series - seasonal
        trend = deseasonalized.rolling(window=period, center=True, min_periods=1).mean()
    residual = series - trend - seasonal
    return {
        "trend": trend.tolist(),
        "seasonal": seasonal.tolist(),
        "residual": residual.tolist(),
    }


def _period_type(day_index: int) -> str:
    if day_index in HOLIDAY_DAYS:
        return "holiday"
    return "weekend" if day_index % 7 in (5, 6) else "weekday"


def _build_demand_series(days: int) -> list[float]:
    series: list[float] = []
    for t in range(days):
        pattern = WEEKDAY_PATTERN[t % 7]
        if t in HOLIDAY_DAYS:
            pattern *= HOLIDAY_BOOST
        series.append((1.0 + TREND_GROWTH * t) * pattern)
    return series


def fluctuation_curves(days: int = FORECAST_DAYS) -> dict:
    """Build order fluctuation factors for weekday, weekend and holiday periods via STL."""
    series = _build_demand_series(days)
    decomposition = stl_decompose(series, STL_PERIOD, STL_ITERATIONS)
    trend = decomposition["trend"]
    ratios = [s / t if t else 1.0 for s, t in zip(series, trend)]
    overall = sum(ratios) / len(ratios)

    by_type: dict[str, list[float]] = {"weekday": [], "weekend": [], "holiday": []}
    weekly: list[list[float]] = [[] for _ in range(STL_PERIOD)]
    for day, ratio in enumerate(ratios):
        by_type[_period_type(day)].append(ratio)
        weekly[day % STL_PERIOD].append(ratio)

    period_factors = {
        name: (sum(vals) / len(vals)) / overall if vals else 1.0
        for name, vals in by_type.items()
    }
    weekly_curve = [(sum(v) / len(v)) / overall if v else 1.0 for v in weekly]
    return {
        "period_factors": period_factors,
        "weekly_curve": weekly_curve,
        "seasonal_component": decomposition["seasonal"][:STL_PERIOD],
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and period fluctuations for a project."""
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    balance = category_balance(project.categories)
    match = 0.8 + 0.4 * balance
    influence = project.category_influence_factor
    in_store_rate = min(1.0, BASE_IN_STORE_RATE * match * influence)
    in_store_visitors = exposure * in_store_rate

    subsidy = project.platform_subsidy_rate
    price_multiplier = 1.0 + project.price_elasticity * subsidy
    order_rate = min(1.0, project.conversion_rate * price_multiplier)
    base_daily_orders = in_store_visitors * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)

    curves = fluctuation_curves(FORECAST_DAYS)
    period_factors = curves["period_factors"]
    forecast = [base_daily_orders * period_factors[_period_type(t)] for t in range(FORECAST_DAYS)]
    predicted = sum(forecast) / len(forecast)
    period_orders = {k: base_daily_orders * v for k, v in period_factors.items()}

    return {
        "location_factor": loc,
        "exposure_visits": exposure,
        "category_balance": balance,
        "category_match": match,
        "category_influence_factor": influence,
        "in_store_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "price_multiplier": price_multiplier,
        "order_conversion_rate": order_rate,
        "base_daily_orders": base_daily_orders,
        "predicted_daily_orders": predicted,
        "customer_unit_price": customer_unit_price,
        "period_factors": period_factors,
        "period_orders": period_orders,
        "weekly_curve": curves["weekly_curve"],
        "forecast_days": FORECAST_DAYS,
    }
