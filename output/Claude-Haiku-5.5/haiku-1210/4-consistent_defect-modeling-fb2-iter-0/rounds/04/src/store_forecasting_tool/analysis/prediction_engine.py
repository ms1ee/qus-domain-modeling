"""Order volume forecasting engine.

Two-tier conversion chain:
    exposure (location factor x daily traffic)
      -> in-store conversion (base conversion x category match)
      -> order conversion (price sensitivity after platform subsidy)
Volume fluctuation curves for weekday / weekend / holiday are produced by an
STL-style additive decomposition (centred trend, seasonal by hour, residual)
of a synthetic hourly history scaled to the predicted daily volume.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: dict[str, float] = {
    "core_commercial": 1.20,
    "tourist": 1.15,
    "commercial": 1.10,
    "transport_hub": 1.10,
    "office": 1.05,
    "campus": 1.00,
    "other": 1.00,
    "residential": 0.90,
}

REFERENCE_PRICE = 30.0
BASE_ORDER_CONVERSION = 0.85
CATEGORY_MATCH_MIN = 0.90
CATEGORY_MATCH_SPAN = 0.20

HOURLY_SHAPE = np.array(
    [0.2, 0.1, 0.05, 0.02, 0.02, 0.05, 0.2, 0.5, 0.9, 1.2, 1.6, 2.2,
     2.6, 2.0, 1.4, 1.2, 1.3, 1.8, 2.4, 2.5, 2.0, 1.4, 0.9, 0.5],
    dtype=float,
)
DAY_TYPE_FACTORS: dict[str, float] = {"weekday": 0.92, "weekend": 1.12, "holiday": 1.30}
HOLIDAY_DAYS = frozenset({14, 15, 16})
HISTORY_WEEKS = 4
DECOMPOSITION_PERIOD = 24
HISTORY_START = "2024-01-01"  # a Monday
DECOMPOSITION_METHOD = "STL-style additive decomposition (period=24h: centred trend, seasonal by hour, residual)"


def build_location_factor(business_circle_type: str) -> float:
    """Location exposure factor for the business district type."""
    key = str(business_circle_type).strip().lower().replace(" ", "_").replace("-", "_")
    return LOCATION_FACTORS.get(key, LOCATION_FACTORS["other"])


def category_match_factor(categories: dict[str, float]) -> float:
    """Category match factor in [0.90, 1.10]; richer category mixes match better."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return CATEGORY_MATCH_MIN
    shares = [v / total for v in values]
    hhi = sum(s * s for s in shares)
    n = len(shares)
    diversity = (1.0 - hhi) / (1.0 - 1.0 / n)
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_SPAN * diversity


def order_conversion_rate(effective_price: float, price_elasticity: float) -> float:
    """Price-sensitive order conversion rate, capped to [0, 1]."""
    if effective_price <= 0:
        return 1.0
    ratio = REFERENCE_PRICE / effective_price
    rate = BASE_ORDER_CONVERSION * (ratio ** price_elasticity)
    return float(min(1.0, max(0.0, rate)))


def _day_type(day_index: int) -> str:
    if day_index in HOLIDAY_DAYS:
        return "holiday"
    return "weekend" if day_index % 7 >= 5 else "weekday"


def _weekly_average_factor() -> float:
    return sum(DAY_TYPE_FACTORS[_day_type(d)] for d in range(7)) / 7.0


def _build_synthetic_history(daily_orders: float) -> pd.Series:
    n_days = HISTORY_WEEKS * 7
    n_hours = n_days * 24
    index = pd.Timestamp(HISTORY_START) + pd.to_timedelta(np.arange(n_hours), unit="h")
    profile = HOURLY_SHAPE / HOURLY_SHAPE.sum()
    weekly = _weekly_average_factor()
    values = np.empty(n_hours, dtype=float)
    for i in range(n_hours):
        day, hour = divmod(i, 24)
        values[i] = daily_orders * DAY_TYPE_FACTORS[_day_type(day)] / weekly * profile[hour]
    return pd.Series(values, index=index, name="orders")


def _stl_style_decompose(series: pd.Series, period: int) -> pd.DataFrame:
    """Additive decomposition: centred moving-average trend, seasonal by position, residual."""
    values = series.astype(float)
    trend = values.rolling(window=period, center=True, min_periods=period // 2).mean().bfill().ffill()
    detrended = values - trend
    positions = np.arange(len(values)) % period
    seasonal_by_pos = detrended.groupby(positions).mean()
    seasonal_by_pos = seasonal_by_pos - seasonal_by_pos.mean()
    seasonal = pd.Series(seasonal_by_pos.reindex(positions).to_numpy(), index=values.index)
    residual = values - trend - seasonal
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_volume_curves(daily_orders: float) -> tuple[dict[str, list[float]], str]:
    """Hourly order curves (24 values per day type) whose daily sum matches the day-type level."""
    base = max(0.0, float(daily_orders))
    history = _build_synthetic_history(base)
    decomposition = _stl_style_decompose(history, DECOMPOSITION_PERIOD)
    observed = decomposition["observed"].to_numpy().reshape(-1, 24)
    day_types = [_day_type(d) for d in range(HISTORY_WEEKS * 7)]
    profile_default = HOURLY_SHAPE / HOURLY_SHAPE.sum()
    weekly = _weekly_average_factor()

    curves: dict[str, list[float]] = {}
    for period_type in ("weekday", "weekend", "holiday"):
        rows = [observed[d] for d, t in enumerate(day_types) if t == period_type]
        shape = np.mean(rows, axis=0) if rows else profile_default.copy()
        total_shape = shape.sum()
        shape = shape / total_shape if total_shape > 0 else profile_default
        daily_total = base * DAY_TYPE_FACTORS[period_type] / weekly
        curves[period_type] = [round(float(x), 4) for x in shape * daily_total]
    return curves, DECOMPOSITION_METHOD


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Forecast average daily orders and the period curves for a project."""
    location_factor = build_location_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * location_factor

    match_factor = category_match_factor(project.categories)
    in_store_rate = min(1.0, max(0.0, project.conversion_rate * match_factor))

    subsidy = project.platform_subsidy_rate
    effective_price = project.avg_item_price * (1.0 - subsidy)
    order_rate = order_conversion_rate(effective_price, project.price_elasticity)

    category_factor = project.category_influence_factor
    daily_orders = exposure * in_store_rate * order_rate * category_factor

    curves, method = build_volume_curves(daily_orders)
    return {
        "daily_customers": project.daily_customers,
        "location_factor": location_factor,
        "exposure": exposure,
        "category_match_factor": match_factor,
        "in_store_conversion_rate": in_store_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": project.price_elasticity,
        "base_unit_price": project.avg_item_price,
        "effective_unit_price": effective_price,
        "order_conversion_rate": order_rate,
        "category_influence_factor": category_factor,
        "predicted_daily_orders": daily_orders,
        "volume_curves": curves,
        "decomposition_method": method,
    }
