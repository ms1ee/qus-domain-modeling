"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors) -> in-store conversion (category match)
    -> order conversion (price sensitivity, platform subsidy elasticity)

The weekday / weekend / holiday fluctuation curve is produced by decomposing a synthetic
one-year daily history with an STL-style decomposition and projecting the estimated
seasonal profile onto the forecast horizon.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import mean
from typing import Any

from ..core.project_models import Project
from .stl import stl_decompose

DEFAULT_SUBSIDY_RATE: float = 0.05
DEFAULT_PRICE_ELASTICITY: float = 1.5
DEFAULT_CATEGORY_INFLUENCE: float = 1.0

BENCHMARK_PRICE: float = 35.0
BASE_ORDER_CONVERSION: float = 0.72
MAX_ORDER_CONVERSION: float = 0.95
HISTORY_DAYS: int = 364
FORECAST_DAYS: int = 28
SYNTHETIC_HOLIDAY_LIFT: float = 1.35
DEFAULT_HOLIDAY_FACTOR: float = 1.25

WEEKLY_PATTERN: tuple[float, ...] = (0.92, 0.90, 0.93, 0.95, 1.08, 1.30, 1.22)  # Mon..Sun
_PATTERN_MEAN: float = sum(WEEKLY_PATTERN) / len(WEEKLY_PATTERN)
WEEKLY_NORM: tuple[float, ...] = tuple(p / _PATTERN_MEAN for p in WEEKLY_PATTERN)

FIXED_HOLIDAYS: tuple[tuple[int, int], ...] = ((1, 1), (5, 1), (10, 1), (12, 25))

LOCATION_FACTORS: dict[str, float] = {
    "commercial": 1.20,
    "business district": 1.20,
    "transport hub": 1.25,
    "office": 1.10,
    "university": 1.15,
    "school": 1.10,
    "tourist": 1.15,
    "mixed": 1.05,
    "residential": 0.95,
    "community": 1.00,
}


def _location_factor(circle_type: str) -> float:
    return LOCATION_FACTORS.get(circle_type.strip().lower(), 1.0)


def _category_match(categories: dict[str, float]) -> float:
    """Category match factor in [0.90, 1.10] based on the diversity of the category mix."""
    positive = [v for v in categories.values() if v > 0]
    if not positive:
        return 1.0
    total = sum(positive)
    probs = [v / total for v in positive]
    entropy = -sum(p * math.log(p) for p in probs)
    n = len(categories)
    normalized = entropy / math.log(n) if n > 1 else 0.0
    normalized = min(max(normalized, 0.0), 1.0)
    return 0.90 + 0.20 * normalized


def _order_conversion(unit_price: float, elasticity: float) -> float:
    """Order conversion rate decreasing with the customer unit price."""
    if unit_price <= 0:
        return MAX_ORDER_CONVERSION
    value = BASE_ORDER_CONVERSION * (BENCHMARK_PRICE / unit_price) ** (elasticity * 0.1)
    return min(MAX_ORDER_CONVERSION, value)


def _is_holiday(day: date) -> bool:
    return (day.month, day.day) in FIXED_HOLIDAYS


def _period_of(day: date) -> str:
    if _is_holiday(day):
        return "holiday"
    if day.weekday() >= 5:
        return "weekend"
    return "weekday"


def _build_history(daily: float, start: date) -> tuple[list[date], list[float]]:
    """Deterministic synthetic daily history ending the day before ``start``."""
    history_start = start - timedelta(days=HISTORY_DAYS)
    dates: list[date] = []
    values: list[float] = []
    for i in range(HISTORY_DAYS):
        day = history_start + timedelta(days=i)
        lift = SYNTHETIC_HOLIDAY_LIFT if _is_holiday(day) else 1.0
        noise = 1.0 + 0.03 * math.sin(i * 0.9)
        dates.append(day)
        values.append(daily * WEEKLY_NORM[day.weekday()] * lift * noise)
    return dates, values


def _estimate_profile(dates: list[date], values: list[float]) -> tuple[list[float], float]:
    """Estimate the multiplicative weekday index (7 values) and the holiday factor."""
    decomposition = stl_decompose(values, period=7)
    samples: list[list[float]] = [[] for _ in range(7)]
    for day, trend, seasonal in zip(dates, decomposition.trend, decomposition.seasonal):
        if trend > 1e-9:
            samples[day.weekday()].append(1.0 + seasonal / trend)
    index = [mean(s) if s else 1.0 for s in samples]
    avg = mean(index)
    index = [i / avg for i in index] if avg > 1e-12 else [1.0] * 7

    holiday_ratios: list[float] = []
    for day, value, trend in zip(dates, values, decomposition.trend):
        if _is_holiday(day) and trend > 1e-9:
            expected = trend * index[day.weekday()]
            if expected > 1e-9:
                holiday_ratios.append(value / expected)
    holiday = mean(holiday_ratios) if holiday_ratios else DEFAULT_HOLIDAY_FACTOR
    holiday = min(max(holiday, 1.0), 3.0)
    return index, holiday


def predict_daily_orders(
    project: Project,
    subsidy_rate: float | None = None,
    category_influence: float | None = None,
    price_elasticity: float | None = None,
    start_date: date | None = None,
) -> dict[str, Any]:
    """Predict average daily orders and the fluctuation curve for the forecast horizon."""
    subsidy = DEFAULT_SUBSIDY_RATE if subsidy_rate is None else float(subsidy_rate)
    elasticity = DEFAULT_PRICE_ELASTICITY if price_elasticity is None else float(price_elasticity)
    cat_influence = (
        DEFAULT_CATEGORY_INFLUENCE if category_influence is None else float(category_influence)
    )
    if not 0.0 <= subsidy < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if cat_influence <= 0:
        raise ValueError("category_influence must be positive")

    # Tier 1: exposure from location factors
    location = _location_factor(project.business_circle_type)
    exposure = project.daily_customers * location

    # Tier 2: in-store conversion from category match
    category_match = _category_match(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * category_match * cat_influence)
    in_store_customers = exposure * in_store_rate

    # Tier 3: order conversion from price sensitivity and subsidy-driven demand lift
    unit_price = project.avg_item_price * (1.0 - subsidy)
    order_conversion = _order_conversion(unit_price, elasticity)
    demand_lift = 1.0 + elasticity * subsidy
    daily_orders = in_store_customers * order_conversion * demand_lift

    start = start_date or date.today()
    if daily_orders > 0:
        history_dates, history_values = _build_history(daily_orders, start)
        index, holiday = _estimate_profile(history_dates, history_values)
    else:
        index, holiday = [1.0] * 7, DEFAULT_HOLIDAY_FACTOR

    raw: list[tuple[date, str, float]] = []
    for k in range(FORECAST_DAYS):
        day = start + timedelta(days=k)
        period = _period_of(day)
        factor = index[day.weekday()] * (holiday if period == "holiday" else 1.0)
        raw.append((day, period, factor))
    raw_mean = mean(f for _, _, f in raw)
    scale = daily_orders / raw_mean if raw_mean > 1e-12 else 0.0
    curve = [
        {"date": day.isoformat(), "period": period, "orders": round(factor * scale, 2)}
        for day, period, factor in raw
    ]

    period_factors = {
        "weekday": round(mean(index[0:5]), 4),
        "weekend": round(mean(index[5:7]), 4),
        "holiday": round(holiday, 4),
    }

    return {
        "predicted_daily_orders": daily_orders,
        "exposure": exposure,
        "location_factor": location,
        "category_match": category_match,
        "category_influence": cat_influence,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_conversion,
        "customer_unit_price": unit_price,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "subsidy_demand_lift": demand_lift,
        "seasonal_index": {
            name: round(value, 4)
            for name, value in zip(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), index)
        },
        "period_factors": period_factors,
        "daily_order_curve": curve,
    }
