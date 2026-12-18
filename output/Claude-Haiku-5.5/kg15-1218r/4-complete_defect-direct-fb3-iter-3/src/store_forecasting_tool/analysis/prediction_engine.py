"""Three-tier order volume forecasting with STL-style fluctuation curves."""

from __future__ import annotations

from datetime import date

import pandas as pd

from ..core.project_models import DAYS_PER_MONTH, Project  # noqa: F401  (kept for typing consistency)

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.80
MIN_CATEGORY_MATCH = 0.50

# Tier 1: exposure multipliers by business district type.
LOCATION_EXPOSURE_FACTORS = {
    "commercial": 1.10,
    "residential": 0.90,
    "office": 1.00,
    "university": 1.05,
    "tourist": 1.15,
    "transport hub": 1.20,
    "mixed": 1.05,
}

# Tier 2: reference category mix used for category-match scoring.
BENCHMARK_CATEGORY_MIX = {"staple": 0.50, "side": 0.30, "beverage": 0.20}

# Synthetic 8-week order history used by the STL-style decomposition.
HISTORY_START = date(2024, 1, 1)  # a Monday
HISTORY_DAYS = 56
HOLIDAY_OFFSETS = (14, 15, 16, 42)
_DOW_BASE_PROFILE = (0.88, 0.86, 0.90, 0.92, 1.06, 1.25, 1.18)  # Mon..Sun
_HOLIDAY_BOOST = 1.35
_TREND_GROWTH_PER_DAY = 0.002
_DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def exposure_factor(business_circle_type: str) -> float:
    """Location-based exposure multiplier."""
    return LOCATION_EXPOSURE_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def category_match_score(categories: dict) -> float:
    """Similarity between the store category mix and the benchmark mix (0.5 to 1.0)."""
    if not categories:
        return MIN_CATEGORY_MATCH
    shares: dict[str, float] = {}
    for key, value in categories.items():
        name = str(key).strip().lower()
        shares[name] = shares.get(name, 0.0) + max(float(value), 0.0)
    total = sum(shares.values())
    if total <= 0:
        return MIN_CATEGORY_MATCH
    shares = {key: value / total for key, value in shares.items()}
    keys = set(shares) | set(BENCHMARK_CATEGORY_MIX)
    distance = sum(
        abs(shares.get(key, 0.0) - BENCHMARK_CATEGORY_MIX.get(key, 0.0)) for key in keys
    )
    return min(1.0, max(MIN_CATEGORY_MATCH, 1.0 - distance / 2.0))


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer-facing unit price after the platform subsidy."""
    subsidy = min(max(float(subsidy_rate), 0.0), 0.95)
    return float(avg_item_price) * (1.0 - subsidy)


def price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand uplift caused by a subsidy-driven price reduction under a constant elasticity model."""
    subsidy = min(max(float(subsidy_rate), 0.0), 0.95)
    customer_price_ratio = 1.0 - subsidy
    return (1.0 / customer_price_ratio) ** float(elasticity)


def decompose_stl_like(series: pd.Series, period: int = 7, iterations: int = 2) -> pd.DataFrame:
    """Seasonal-trend decomposition (STL-style, iterative loess-free moving-average variant)."""
    if period < 2 or len(series) < 2 * period:
        raise ValueError("series is too short for the requested decomposition period")
    positions = pd.Series([i % period for i in range(len(series))], index=series.index)
    trend = series.rolling(period, center=True, min_periods=1).mean()
    seasonal = pd.Series(0.0, index=series.index)
    for _ in range(iterations):
        seasonal_means = (series - trend).groupby(positions).mean()
        seasonal = positions.map(seasonal_means)
        seasonal = seasonal - seasonal.mean()
        trend = (series - seasonal).rolling(period, center=True, min_periods=1).mean()
    residual = series - trend - seasonal
    return pd.DataFrame({"trend": trend, "seasonal": seasonal, "residual": residual})


def build_order_curves(base_daily_orders: float) -> dict:
    """Generate weekday, weekend and holiday order volume curves via decomposition."""
    base = float(base_daily_orders)
    index = pd.date_range(pd.Timestamp(HISTORY_START), periods=HISTORY_DAYS, freq="D")
    holiday_flags = [i in HOLIDAY_OFFSETS for i in range(HISTORY_DAYS)]
    holiday_mask = pd.Series(holiday_flags, index=index)
    dow = pd.Series(index.dayofweek, index=index)

    values = [
        _DOW_BASE_PROFILE[i % 7]
        * (1.0 + _TREND_GROWTH_PER_DAY * i)
        * (_HOLIDAY_BOOST if holiday_flags[i] else 1.0)
        for i in range(HISTORY_DAYS)
    ]
    history = pd.Series(values, index=index, name="relative_orders")
    parts = decompose_stl_like(history, period=7)
    ratio = history / parts["trend"]
    normalizer = float(ratio.mean())

    def level(mask: pd.Series) -> float:
        subset = ratio[mask]
        if len(subset) == 0 or normalizer == 0:
            return base
        return base * float(subset.mean()) / normalizer

    weekday = level((~holiday_mask) & (dow < 5))
    weekend = level((~holiday_mask) & (dow >= 5))
    holiday = level(holiday_mask)
    dow_means = ratio.groupby(dow).mean()
    day_of_week = {
        _DAY_NAMES[d]: round(base * float(dow_means[d]) / normalizer, 2) if normalizer else round(base, 2)
        for d in range(7)
    }
    return {
        "weekday": round(weekday, 2),
        "weekend": round(weekend, 2),
        "holiday": round(holiday, 2),
        "day_of_week": day_of_week,
    }


def build_prediction(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_factor: float = DEFAULT_CATEGORY_FACTOR,
) -> dict:
    """Run the three-tier conversion chain with adjustable operating parameters."""
    location_factor = exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    category_match = category_match_score(project.categories)
    in_store_conversion = min(1.0, project.conversion_rate * category_match)

    demand_multiplier = price_demand_multiplier(subsidy_rate, elasticity)
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    orders = exposure * in_store_conversion * order_conversion * float(category_factor)
    orders = max(orders, 0.0)

    return {
        "predicted_daily_orders": round(orders, 2),
        "exposure": round(exposure, 2),
        "location_factor": location_factor,
        "category_match": round(category_match, 4),
        "in_store_conversion": round(in_store_conversion, 4),
        "demand_multiplier": round(demand_multiplier, 4),
        "order_conversion": round(order_conversion, 4),
        "category_factor": float(category_factor),
        "subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(elasticity),
        "customer_unit_price": round(customer_unit_price(project.avg_item_price, subsidy_rate), 2),
        "period_curves": build_order_curves(orders),
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders with default subsidy, elasticity and category factor."""
    return build_prediction(project)
