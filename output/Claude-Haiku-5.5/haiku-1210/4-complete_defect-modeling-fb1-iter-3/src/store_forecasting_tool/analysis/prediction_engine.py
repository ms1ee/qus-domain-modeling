"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factors) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)

Time-period fluctuation curves (weekday / weekend / holiday) are produced by an
STL-style decomposition (LOESS trend, cycle-subseries seasonal smoothing).
The project file stores no transaction history, so a daily history is
synthesised from the predicted steady-state volume using a weekday and holiday
profile with deterministic noise; the decomposition recovers the components and
projects them forward. The forecast curves are scaled so that their average
equals the predicted daily orders of the conversion chain.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from typing import Any, Optional

DISTRICT_EXPOSURE_FACTORS: dict[str, float] = {
    "commercial": 1.15,
    "business": 1.10,
    "office": 1.10,
    "tourist": 1.20,
    "transport hub": 1.25,
    "transport": 1.25,
    "university": 1.05,
    "campus": 1.05,
    "mixed": 1.00,
    "residential": 0.90,
}
DEFAULT_DISTRICT_FACTOR = 1.0
BASE_EXPOSURE_RATE = 0.65
MAX_EXPOSURE_RATE = 0.98
BASE_ORDER_CONVERSION_RATE = 0.70
MAX_ORDER_CONVERSION_RATE = 0.95
CATEGORY_MATCH_FLOOR = 0.80
CATEGORY_MATCH_SPAN = 0.40
DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

HISTORY_WEEKS = 8
HISTORY_DAYS = HISTORY_WEEKS * 7
FORECAST_DAYS = 28
STL_PERIOD = 7
STL_INNER_ITERATIONS = 2
STL_CYCLE_WINDOW = 5
TREND_WINDOW = 15
WEEKDAY_PATTERN = (1.00, 1.00, 1.00, 1.02, 1.08, 1.20, 1.15)  # Monday .. Sunday
HOLIDAY_UPLIFT = 1.25
HOLIDAY_DATES = frozenset({(1, 1), (5, 1), (10, 1)})  # (month, day)
NOISE_AMPLITUDE = 0.02
RANDOM_SEED = 20240101


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _attr_float(obj: Any, name: str, default: float) -> float:
    value = getattr(obj, name, None)
    if value is None:
        return float(default)
    return float(value)


def _district_factor(business_circle_type: str) -> float:
    key = str(business_circle_type).strip().lower()
    if key in DISTRICT_EXPOSURE_FACTORS:
        return DISTRICT_EXPOSURE_FACTORS[key]
    for known, factor in DISTRICT_EXPOSURE_FACTORS.items():
        if known in key:
            return factor
    return DEFAULT_DISTRICT_FACTOR


def exposure_rate(project: Any) -> float:
    """Exposure rate: share of passing customers who see the store (location factor)."""
    return _clamp(BASE_EXPOSURE_RATE * _district_factor(project.business_circle_type),
                  0.0, MAX_EXPOSURE_RATE)


def category_match_factor(categories: dict[str, float]) -> float:
    """In-store conversion multiplier from category structure.

    A well-diversified menu (normalised Simpson diversity) yields a higher match;
    a single-category menu receives the floor value.
    """
    values = [max(0.0, float(v)) for v in categories.values()]
    values = [v for v in values if v > 0]
    count = len(values)
    if count <= 1:
        return CATEGORY_MATCH_FLOOR
    total = sum(values)
    shares = [v / total for v in values]
    diversity = 1.0 - sum(s * s for s in shares)
    max_diversity = 1.0 - 1.0 / count
    normalised = diversity / max_diversity if max_diversity > 0 else 1.0
    return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * _clamp(normalised, 0.0, 1.0)


def order_conversion_rate(subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate; a price cut of ``subsidy_rate`` lifts demand by elasticity x subsidy."""
    return _clamp(BASE_ORDER_CONVERSION_RATE * (1.0 + elasticity * subsidy_rate),
                  0.0, MAX_ORDER_CONVERSION_RATE)


def subsidized_unit_price(item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy discount."""
    return item_price * (1.0 - subsidy_rate)


def _is_holiday(day: date) -> bool:
    return (day.month, day.day) in HOLIDAY_DATES


def _period_type(day: date) -> str:
    if _is_holiday(day):
        return "holiday"
    if day.weekday() >= 5:
        return "weekend"
    return "weekday"


def _centered_moving_average(values: list[float], window: int) -> list[float]:
    count = len(values)
    half = window // 2
    result: list[float] = []
    for i in range(count):
        lo = max(0, i - half)
        hi = min(count, i + half + 1)
        segment = values[lo:hi]
        result.append(sum(segment) / len(segment))
    return result


def _loess_smooth(values: list[float], window: int) -> list[float]:
    """Local linear LOESS smoother with tricube weights (pure Python)."""
    count = len(values)
    if count < 3:
        return list(values)
    window = min(max(window, 2), count)
    half = window // 2
    smoothed: list[float] = []
    for i in range(count):
        lo = min(max(0, i - half), count - window)
        xs = range(lo, lo + window)
        dmax = max(max(i - lo, lo + window - 1 - i), 1)
        weights = [(1.0 - (abs(j - i) / (dmax + 1.0)) ** 3) ** 3 for j in xs]
        sum_w = sum(weights)
        mean_x = sum(w * j for w, j in zip(weights, xs)) / sum_w
        mean_y = sum(w * values[j] for w, j in zip(weights, xs)) / sum_w
        sxx = sum(w * (j - mean_x) ** 2 for w, j in zip(weights, xs))
        sxy = sum(w * (j - mean_x) * (values[j] - mean_y) for w, j in zip(weights, xs))
        slope = sxy / sxx if sxx > 1e-12 else 0.0
        smoothed.append(mean_y + slope * (i - mean_x))
    return smoothed


def stl_decompose(values: list[float], period: int = STL_PERIOD) -> tuple[list[float], list[float], list[float]]:
    """STL-style additive decomposition returning (trend, seasonal, residual)."""
    count = len(values)
    if count < 2 * period:
        raise ValueError("At least two full periods are required for decomposition.")
    trend = [0.0] * count
    seasonal = [0.0] * count
    for _ in range(STL_INNER_ITERATIONS):
        detrended = [v - t for v, t in zip(values, trend)]
        cycle = [0.0] * count
        for phase in range(period):
            indices = list(range(phase, count, period))
            smooth = _loess_smooth([detrended[i] for i in indices], STL_CYCLE_WINDOW)
            for index, value in zip(indices, smooth):
                cycle[index] = value
        low_pass = _centered_moving_average(_centered_moving_average(cycle, period), 3)
        seasonal = [c - l for c, l in zip(cycle, low_pass)]
        deseasoned = [v - s for v, s in zip(values, seasonal)]
        trend = _loess_smooth(deseasoned, TREND_WINDOW)
    residual = [v - t - s for v, t, s in zip(values, trend, seasonal)]
    return trend, seasonal, residual


def _generate_history(base_orders: float, today: date) -> tuple[list[date], list[float]]:
    rng = random.Random(RANDOM_SEED)
    start = today - timedelta(days=HISTORY_DAYS)
    mean_pattern = sum(WEEKDAY_PATTERN) / len(WEEKDAY_PATTERN)
    dates: list[date] = []
    values: list[float] = []
    for offset in range(HISTORY_DAYS):
        day = start + timedelta(days=offset)
        factor = WEEKDAY_PATTERN[day.weekday()] / mean_pattern
        if _is_holiday(day):
            factor *= HOLIDAY_UPLIFT
        noise = 1.0 + rng.uniform(-NOISE_AMPLITUDE, NOISE_AMPLITUDE)
        dates.append(day)
        values.append(base_orders * factor * noise)
    return dates, values


def _average_by_weekday(dates: list[date], values: list[float]) -> dict[int, float]:
    sums: dict[int, float] = {}
    counts: dict[int, int] = {}
    for day, value in zip(dates, values):
        key = day.weekday()
        sums[key] = sums.get(key, 0.0) + value
        counts[key] = counts.get(key, 0) + 1
    return {key: sums[key] / counts[key] for key in sums}


def _holiday_effect(dates: list[date], residual: list[float], base_orders: float) -> float:
    values = [r for day, r in zip(dates, residual) if _is_holiday(day)]
    if values:
        return sum(values) / len(values)
    return (HOLIDAY_UPLIFT - 1.0) * base_orders


def _forecast_curves(
    base_orders: float, today: date
) -> tuple[list[dict[str, Any]], dict[str, float]]:
    history_dates, history_values = _generate_history(base_orders, today)
    trend, seasonal, residual = stl_decompose(history_values, STL_PERIOD)
    seasonal_by_weekday = _average_by_weekday(history_dates, seasonal)
    holiday_effect = _holiday_effect(history_dates, residual, base_orders)
    trend_level = trend[-1]

    forecast_dates = [today + timedelta(days=j) for j in range(FORECAST_DAYS)]
    raw = [
        max(0.0, trend_level + seasonal_by_weekday[day.weekday()]
            + (holiday_effect if _is_holiday(day) else 0.0))
        for day in forecast_dates
    ]
    mean_raw = sum(raw) / len(raw)
    scale = base_orders / mean_raw if mean_raw > 1e-9 else 0.0
    scaled = [value * scale for value in raw]

    curves = [
        {
            "periodType": _period_type(day),
            "timeIndex": index + 1,
            "orderVolume": round(value, 2),
            "date": day.isoformat(),
        }
        for index, (day, value) in enumerate(zip(forecast_dates, scaled))
    ]

    def period_mean(kind: str) -> float:
        selected = [v for v, day in zip(scaled, forecast_dates) if _period_type(day) == kind]
        if selected:
            return sum(selected) / len(selected)
        # No such day inside the horizon: evaluate a representative day instead.
        mean_seasonal = sum(seasonal_by_weekday.values()) / len(seasonal_by_weekday)
        return max(0.0, trend_level + mean_seasonal + holiday_effect) * scale

    period_averages = {
        "weekday": round(period_mean("weekday"), 2),
        "weekend": round(period_mean("weekend"), 2),
        "holiday": round(period_mean("holiday"), 2),
    }
    return curves, period_averages


def predict_daily_orders(project: Any) -> dict[str, Any]:
    """Predict average daily orders and fluctuation curves for a project.

    Returns a dictionary including ``predicted_daily_orders``,
    ``adjusted_avg_item_price`` (customer unit price after subsidy),
    conversion rates, ``volume_curves`` (list of dicts with periodType,
    timeIndex, orderVolume, date) and ``period_averages``.
    """
    subsidy = _attr_float(project, "platform_subsidy_rate", DEFAULT_SUBSIDY_RATE)
    elasticity = _attr_float(project, "price_elasticity_coefficient", DEFAULT_ELASTICITY)
    category_factor = _attr_float(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE)

    exposure = exposure_rate(project)
    exposed_customers = max(0.0, float(project.daily_customers)) * exposure
    match = category_match_factor(project.categories)
    in_store_rate = _clamp(float(project.conversion_rate) * match, 0.0, 1.0)
    order_rate = order_conversion_rate(subsidy, elasticity)
    unit_price = subsidized_unit_price(float(project.avg_item_price), subsidy)

    base_orders = max(0.0, exposed_customers * in_store_rate * order_rate * category_factor)
    curves, period_averages = _forecast_curves(base_orders, date.today())
    holiday_effect_note = period_averages["holiday"]

    return {
        "exposure_rate": round(exposure, 4),
        "exposed_customers": round(exposed_customers, 2),
        "category_match_factor": round(match, 4),
        "category_influence_factor": round(category_factor, 4),
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "platform_subsidy_rate": round(subsidy, 4),
        "price_elasticity_coefficient": round(elasticity, 4),
        "adjusted_avg_item_price": round(unit_price, 2),
        "predicted_daily_orders": round(base_orders, 2),
        "average_daily_orders": round(base_orders, 2),
        "volume_curves": curves,
        "period_averages": period_averages,
        "holiday_volume_estimate": holiday_effect_note,
    }
