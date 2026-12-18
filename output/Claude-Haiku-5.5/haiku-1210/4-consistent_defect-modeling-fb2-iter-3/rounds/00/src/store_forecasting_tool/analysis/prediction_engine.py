"""Order volume forecasting engine.

Conversion chain:
  exposure (location factor) -> in-store conversion (category match)
  -> order conversion (price sensitivity under platform subsidy).
Time-period fluctuation curves (weekday / weekend / holiday) are produced with an
STL-style decomposition (trend + seasonal + residual), implemented with the standard library.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Mapping, Tuple

BASE_EXPOSURE_RATE = 0.6
BASE_ORDER_CONVERSION_RATE = 0.6
DEFAULT_LOCATION_FACTOR = 0.85
BUSINESS_CIRCLE_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial": 1.0,
    "business": 1.0,
    "office": 0.95,
    "mixed": 0.95,
    "campus": 0.9,
    "residential": 0.8,
    "tourist": 1.1,
    "transit": 1.05,
}
CATEGORY_BASE_MATCH = 0.6
MAX_SUBSIDY_RATE = 0.95
STL_PERIOD = 7
STL_ITERATIONS = 3
SERIES_WEEKS = 8
WEEKDAY_PATTERN = (1.0, 1.0, 1.0, 1.0, 1.1, 1.3, 1.2)  # Mon..Sun
HOLIDAY_MULTIPLIER = 1.4
HOLIDAY_DAY_INDEXES = (14, 15, 16)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def exposure_rate(project) -> float:
    """Exposure probability from the location (business district) factor."""
    key = str(project.business_circle_type).strip().lower()
    factor = BUSINESS_CIRCLE_EXPOSURE_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)
    return _clamp(BASE_EXPOSURE_RATE * factor, 0.0, 1.0)


def category_match_factor(categories: Mapping[str, float], influence: float) -> float:
    """Category match from category diversity, scaled by the category influence factor."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if total <= 0:
        return CATEGORY_BASE_MATCH * influence
    shares = [v / total for v in values]
    hhi = sum(s * s for s in shares)
    diversity = 1.0 - hhi
    match = CATEGORY_BASE_MATCH + (1.0 - CATEGORY_BASE_MATCH) * diversity
    return match * influence


def price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand response to the platform-subsidised customer price."""
    s = _clamp(float(subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    price_ratio = 1.0 - s
    return price_ratio ** (-float(elasticity))


def _centered_moving_average(values: List[float], window: int) -> List[float]:
    n = len(values)
    half = window // 2
    out: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        segment = values[lo:hi]
        out.append(sum(segment) / len(segment))
    return out


def decompose_stl_style(
    values: List[float], period: int = STL_PERIOD, iterations: int = STL_ITERATIONS
) -> Tuple[List[float], List[float], List[float]]:
    """STL-style additive decomposition returning (trend, seasonal, residual)."""
    n = len(values)
    y = [float(v) for v in values]
    phase = [i % period for i in range(n)]
    trend = _centered_moving_average(y, period)
    seasonal = [0.0] * n
    for _ in range(iterations):
        detrended = [y[i] - trend[i] for i in range(n)]
        sums = [0.0] * period
        counts = [0] * period
        for i in range(n):
            sums[phase[i]] += detrended[i]
            counts[phase[i]] += 1
        means = [sums[p] / counts[p] if counts[p] else 0.0 for p in range(period)]
        avg = sum(means) / period
        means = [m - avg for m in means]
        seasonal = [means[phase[i]] for i in range(n)]
        deseasonalized = [y[i] - seasonal[i] for i in range(n)]
        trend = _centered_moving_average(deseasonalized, period)
    residual = [y[i] - trend[i] - seasonal[i] for i in range(n)]
    return trend, seasonal, residual


def time_period_fluctuations(base_daily: float) -> Tuple[Dict[str, float], Dict[str, float], List[float]]:
    """Return (fluctuation factors, period volumes, fitted daily curve) for weekday/weekend/holiday."""
    total_days = SERIES_WEEKS * 7
    holiday_set = set(HOLIDAY_DAY_INDEXES)
    if base_daily <= 0:
        zero = {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0}
        return {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0}, zero, [0.0] * total_days

    shape: List[float] = []
    for d in range(total_days):
        w = WEEKDAY_PATTERN[d % 7]
        if d in holiday_set:
            w *= HOLIDAY_MULTIPLIER
        shape.append(w)
    mean_shape = sum(shape) / total_days
    series = [base_daily * w / mean_shape for w in shape]

    trend, seasonal, _ = decompose_stl_style(series)
    fitted = [max(0.0, trend[i] + seasonal[i]) for i in range(total_days)]
    overall = sum(fitted) / total_days

    if overall <= 0:
        factors = {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0}
    else:
        def group_mean(predicate: Callable[[int], bool]) -> float:
            vals = [fitted[i] for i in range(total_days) if predicate(i)]
            return sum(vals) / len(vals) if vals else overall

        weekday = group_mean(lambda i: i % 7 < 5 and i not in holiday_set)
        weekend = group_mean(lambda i: i % 7 >= 5 and i not in holiday_set)
        holiday = group_mean(lambda i: i in holiday_set)
        factors = {
            "weekday": weekday / overall,
            "weekend": weekend / overall,
            "holiday": holiday / overall,
        }
    volumes = {k: base_daily * v for k, v in factors.items()}
    return factors, volumes, fitted


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders through the two-tier conversion chain."""
    exposure = exposure_rate(project)
    exposed_customers = max(float(project.daily_customers), 0.0) * exposure

    category_match = category_match_factor(project.categories, float(project.category_influence_factor))
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)
    in_store_customers = exposed_customers * in_store_rate

    demand_mult = price_demand_multiplier(project.subsidy_rate, project.price_elasticity)
    order_rate = _clamp(BASE_ORDER_CONVERSION_RATE * demand_mult, 0.0, 1.0)

    predicted_daily_orders = in_store_customers * order_rate
    customer_unit_price = float(project.avg_item_price) * (1.0 - _clamp(float(project.subsidy_rate), 0.0, MAX_SUBSIDY_RATE))

    factors, volumes, curve = time_period_fluctuations(predicted_daily_orders)

    return {
        "exposure_rate": exposure,
        "exposed_customers": exposed_customers,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "price_demand_multiplier": demand_mult,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted_daily_orders,
        "customer_unit_price": customer_unit_price,
        "fluctuation_factors": factors,
        "time_period_volumes": volumes,
        "fluctuation_curve": [round(v, 2) for v in curve],
    }
