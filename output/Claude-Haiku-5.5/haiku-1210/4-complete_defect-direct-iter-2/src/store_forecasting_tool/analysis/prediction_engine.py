"""Three-tier order volume forecasting engine with STL-style fluctuation curves.

Conversion chain:
    exposure (location factor x traffic)
    -> in-store conversion (category match x category influence)
    -> order conversion (price sensitivity under platform subsidy)
"""

from __future__ import annotations

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
DEFAULT_HOLIDAY_FACTOR = 1.5

BASE_IN_STORE_RATE = 0.75
CATEGORY_MISMATCH_PENALTY = 0.3
UNKNOWN_CATEGORY_MATCH = 0.7

STL_PERIOD = 7
CYCLE_DAYS = 28
# Relative demand by weekday (Monday ... Sunday).
WEEKDAY_PROFILE = (0.92, 0.94, 0.96, 1.00, 1.12, 1.30, 1.22)
# Holiday day indices inside the 28-day synthetic cycle.
HOLIDAY_DAYS = (7, 8, 9)

LOCATION_FACTORS = {
    "commercial": 1.20,
    "transport_hub": 1.25,
    "tourist": 1.15,
    "office": 1.10,
    "residential": 1.00,
    "campus": 0.95,
    "community": 0.90,
}

_settings: dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence": DEFAULT_CATEGORY_INFLUENCE,
    "holiday_factor": DEFAULT_HOLIDAY_FACTOR,
}


def configure(
    *,
    subsidy_rate: float | None = None,
    price_elasticity: float | None = None,
    category_influence: float | None = None,
    holiday_factor: float | None = None,
) -> dict:
    """Update forecasting parameters (values left as None are unchanged)."""
    if subsidy_rate is not None:
        if not 0.0 <= float(subsidy_rate) <= 0.5:
            raise ValueError("subsidy_rate must be between 0 and 0.5")
        _settings["subsidy_rate"] = float(subsidy_rate)
    if price_elasticity is not None:
        if float(price_elasticity) < 0:
            raise ValueError("price_elasticity must not be negative")
        _settings["price_elasticity"] = float(price_elasticity)
    if category_influence is not None:
        if float(category_influence) < 0:
            raise ValueError("category_influence must not be negative")
        _settings["category_influence"] = float(category_influence)
    if holiday_factor is not None:
        if float(holiday_factor) < 0:
            raise ValueError("holiday_factor must not be negative")
        _settings["holiday_factor"] = float(holiday_factor)
    return get_settings()


def get_settings() -> dict:
    """Return a copy of the current forecasting parameters."""
    return dict(_settings)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    return LOCATION_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match(categories: dict) -> float:
    """In-store match score in [0, 1] comparing the category mix with a balanced ideal mix."""
    values = [max(0.0, float(value)) for value in categories.values()]
    count = len(values)
    if count == 0:
        return 1.0
    total = sum(values)
    if total <= 0:
        return UNKNOWN_CATEGORY_MATCH
    ideal = 1.0 / count
    deviation = sum(abs(value / total - ideal) for value in values) / 2.0
    return max(0.0, 1.0 - CATEGORY_MISMATCH_PENALTY * deviation)


def order_conversion_rate(base_rate: float, subsidy_rate: float, elasticity: float) -> float:
    """Order conversion adjusted by price sensitivity to the platform subsidy.

    The subsidy lowers the customer unit price by ``subsidy_rate``; with price elasticity
    ``elasticity`` demand (and conversion) rises by ``elasticity * subsidy_rate``.
    """
    uplift = 1.0 + elasticity * subsidy_rate
    return min(1.0, max(0.0, float(base_rate) * uplift))


def _moving_average(values: list[float], window: int) -> list[float]:
    """Centred moving average with shrinking windows at the edges."""
    n = len(values)
    half = window // 2
    result = []
    for i in range(n):
        low = max(0, i - half)
        high = min(n, i + half + 1)
        result.append(sum(values[low:high]) / (high - low))
    return result


def _stl_decompose(values: list[float], period: int = STL_PERIOD, iterations: int = 3):
    """Simplified STL decomposition (moving-average trend, cycle-subseries seasonal).

    Returns ``(trend, seasonal, residual)`` lists aligned with ``values``.
    """
    n = len(values)
    seasonal = [0.0] * n
    trend = [sum(values) / n] * n
    for _ in range(iterations):
        deseasonal = [value - s for value, s in zip(values, seasonal)]
        trend = _moving_average(deseasonal, period)
        detrended = [value - t for value, t in zip(values, trend)]
        phase_means = []
        for phase in range(period):
            segment = detrended[phase::period]
            phase_means.append(sum(segment) / len(segment))
        centre = sum(phase_means) / period
        phase_means = [mean - centre for mean in phase_means]
        seasonal = [phase_means[i % period] for i in range(n)]
    residual = [value - t - s for value, t, s in zip(values, trend, seasonal)]
    return trend, seasonal, residual


def build_fluctuation_curve(base_daily_orders: float, holiday_factor: float) -> dict:
    """Generate weekday/weekend/holiday order fluctuation curves via STL decomposition."""
    base = max(0.0, float(base_daily_orders))
    mean_profile = sum(WEEKDAY_PROFILE) / len(WEEKDAY_PROFILE)
    series = [base * WEEKDAY_PROFILE[day % 7] / mean_profile for day in range(CYCLE_DAYS)]
    trend, seasonal, _ = _stl_decompose(series, STL_PERIOD)

    if base > 0:
        factors = [1.0 + seasonal[day] / base for day in range(7)]
    else:
        factors = [1.0] * 7
    curve = [base * factor for factor in factors]

    weekday = sum(curve[:5]) / 5.0
    weekend = sum(curve[5:]) / 2.0
    holiday_level = sum(curve[day % 7] for day in HOLIDAY_DAYS) / len(HOLIDAY_DAYS)
    holiday = holiday_level * holiday_factor
    return {
        "weekly_curve": curve,
        "seasonal_factors": factors,
        "period_orders": {"weekday": weekday, "weekend": weekend, "holiday": holiday},
        "trend_level": sum(trend) / len(trend),
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the forecasting chain for a project."""
    settings = get_settings()
    subsidy = settings["subsidy_rate"]
    elasticity = settings["price_elasticity"]

    location = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * location

    match = category_match(project.categories)
    in_store = max(0.0, min(1.0, BASE_IN_STORE_RATE * match * settings["category_influence"]))

    order_rate = order_conversion_rate(project.conversion_rate, subsidy, elasticity)
    daily_orders = exposure * in_store * order_rate

    fluctuation = build_fluctuation_curve(daily_orders, settings["holiday_factor"])
    return {
        "daily_orders": daily_orders,
        "exposure_visits": exposure,
        "location_factor": location,
        "category_match": match,
        "category_influence": settings["category_influence"],
        "in_store_rate": in_store,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "holiday_factor": settings["holiday_factor"],
        "customer_unit_price": float(project.avg_item_price) * (1.0 - subsidy),
        "period_orders": fluctuation["period_orders"],
        "weekly_curve": fluctuation["weekly_curve"],
        "seasonal_factors": fluctuation["seasonal_factors"],
        "trend_level": fluctuation["trend_level"],
    }
