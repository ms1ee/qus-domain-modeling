"""Three-tier order volume forecasting with STL-style seasonal decomposition."""
from __future__ import annotations

import random
from typing import Any, Dict, List

import pandas as pd

from ..core.project_models import Project

# Stage 1: exposure rate by location factor.
LOCATION_EXPOSURE_FACTORS = {
    "core": 1.00,
    "transport hub": 0.95,
    "commercial": 0.90,
    "tourist": 0.90,
    "campus": 0.85,
    "office": 0.80,
    "residential": 0.75,
}
DEFAULT_EXPOSURE_FACTOR = 0.80

# Stage 2: in-store conversion rate based on category match.
BASE_IN_STORE_RATE = 0.60
IDEAL_DIVERSITY = 0.75  # Simpson diversity of an even four-category mix

# Seasonal / fluctuation model.
SEASON_PERIOD = 7
HISTORY_WEEKS = 8
HOLIDAY_UPLIFT = (1.10, 1.30, 1.05)  # holiday eve, holiday, post-holiday
WEEKLY_PROFILES = {
    "default": [0.90, 0.92, 0.95, 1.00, 1.08, 1.25, 1.20],
    "office": [1.05, 1.08, 1.10, 1.08, 1.05, 0.70, 0.60],
    "residential": [0.88, 0.90, 0.92, 0.95, 1.05, 1.22, 1.25],
    "campus": [0.95, 1.00, 1.00, 1.02, 1.05, 1.10, 1.00],
    "tourist": [0.85, 0.85, 0.88, 0.92, 1.05, 1.30, 1.35],
}


def _circle_key(business_circle_type: str) -> str:
    return str(business_circle_type).strip().lower()


def location_exposure_rate(project: Project) -> float:
    """Stage 1: exposure rate based on location factors."""
    return LOCATION_EXPOSURE_FACTORS.get(_circle_key(project.business_circle_type), DEFAULT_EXPOSURE_FACTOR)


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match score in [0, 1] based on category diversity."""
    props = [value for value in categories.values() if value > 0]
    total = sum(props)
    if len(props) <= 1 or total <= 0:
        return 0.0
    shares = [value / total for value in props]
    diversity = 1.0 - sum(share * share for share in shares)
    return max(0.0, min(1.0, diversity / IDEAL_DIVERSITY))


def in_store_conversion_rate(categories: Dict[str, float]) -> float:
    """Stage 2: in-store conversion rate based on category match."""
    match = category_match_score(categories)
    return max(0.0, min(1.0, BASE_IN_STORE_RATE * (0.7 + 0.6 * match)))


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from price elasticity when platform subsidy lowers customer price."""
    price_ratio = 1.0 - subsidy_rate
    if price_ratio <= 0:
        raise ValueError("platform subsidy rate must be below 100%")
    return price_ratio ** (-elasticity)


def customer_unit_price(project: Project) -> float:
    """Customer unit price after the platform subsidy is applied."""
    return project.avg_item_price * (1.0 - project.subsidy_rate)


def order_conversion_rate(project: Project) -> float:
    """Stage 3: order conversion rate adjusted by price sensitivity."""
    multiplier = subsidy_demand_multiplier(project.subsidy_rate, project.price_elasticity)
    return min(1.0, project.conversion_rate * multiplier)


def generate_synthetic_history(business_circle_type: str, weeks: int = HISTORY_WEEKS, seed: int = 2024) -> pd.Series:
    """Build a deterministic relative daily volume history with weekly seasonality, trend and noise."""
    profile = WEEKLY_PROFILES.get(_circle_key(business_circle_type), WEEKLY_PROFILES["default"])
    rng = random.Random(seed)
    index = pd.date_range("2024-01-01", periods=weeks * SEASON_PERIOD, freq="D")
    values = []
    for position, timestamp in enumerate(index):
        trend = 1.0 + 0.002 * position
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(profile[timestamp.dayofweek] * trend * noise)
    return pd.Series(values, index=index, name="relative_volume")


def stl_decompose(series: pd.Series, period: int = SEASON_PERIOD, iterations: int = 3) -> Dict[str, Any]:
    """STL-style decomposition: iterative moving-average trend and weekday seasonal means."""
    weekday = pd.Series(series.index.dayofweek, index=series.index)
    seasonal_full = pd.Series(0.0, index=series.index)
    seasonal_means = pd.Series(0.0, index=range(period))
    trend = series.rolling(period, center=True, min_periods=1).mean()
    for _ in range(max(1, iterations)):
        deseasonalized = series - seasonal_full
        trend = deseasonalized.rolling(period, center=True, min_periods=1).mean()
        detrended = series - trend
        seasonal_means = detrended.groupby(weekday).mean()
        seasonal_means = seasonal_means - seasonal_means.mean()
        seasonal_full = weekday.map(seasonal_means).astype(float)
    residual = series - trend - seasonal_full
    seasonal_profile = [float(seasonal_means.get(day, 0.0)) for day in range(period)]
    return {"seasonal": seasonal_profile, "trend": trend, "residual": residual}


def seasonal_factors(series: pd.Series, decomposition: Dict[str, Any]) -> List[float]:
    """Convert seasonal components into multiplicative weekday factors averaging 1.0."""
    level = float(series.mean()) or 1.0
    raw = [1.0 + component / level for component in decomposition["seasonal"]]
    mean_raw = sum(raw) / len(raw)
    return [value / mean_raw for value in raw]


def build_volume_fluctuation_curves(average_orders: float, factors: List[float]) -> List[Dict[str, Any]]:
    """Weekday, weekend and holiday order volume curves."""
    weekday = [round(average_orders * factors[day], 2) for day in range(5)]
    weekend = [round(average_orders * factors[day], 2) for day in (5, 6)]
    holiday = [
        round(average_orders * factors[5] * HOLIDAY_UPLIFT[0], 2),
        round(average_orders * factors[6] * HOLIDAY_UPLIFT[1], 2),
        round(average_orders * HOLIDAY_UPLIFT[2], 2),
    ]
    return [
        {"periodType": "weekday", "volumeValues": weekday},
        {"periodType": "weekend", "volumeValues": weekend},
        {"periodType": "holiday", "volumeValues": holiday},
    ]


def predict_daily_orders(project: Project) -> dict:
    """Run the three-tier forecasting chain and the seasonal fluctuation model."""
    exposure = location_exposure_rate(project)
    exposed_customers = project.daily_customers * exposure
    match = category_match_score(project.categories)
    in_store = in_store_conversion_rate(project.categories)
    demand_multiplier = subsidy_demand_multiplier(project.subsidy_rate, project.price_elasticity)
    order_conv = order_conversion_rate(project)
    category_influence = project.category_influence

    average_orders = exposed_customers * in_store * order_conv * category_influence

    history = generate_synthetic_history(project.business_circle_type)
    decomposition = stl_decompose(history)
    factors = seasonal_factors(history, decomposition)
    curves = build_volume_fluctuation_curves(average_orders, factors)

    return {
        "exposure_rate": round(exposure, 4),
        "exposed_customers": round(exposed_customers, 2),
        "category_match_score": round(match, 4),
        "in_store_conversion_rate": round(in_store, 4),
        "subsidy_demand_multiplier": round(demand_multiplier, 4),
        "order_conversion_rate": round(order_conv, 4),
        "category_influence": round(category_influence, 4),
        "predicted_daily_orders": round(average_orders, 2),
        "customer_unit_price": round(customer_unit_price(project), 2),
        "seasonal_factors": {
            name: round(value, 4)
            for name, value in zip(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], factors)
        },
        "volume_curves": curves,
    }
