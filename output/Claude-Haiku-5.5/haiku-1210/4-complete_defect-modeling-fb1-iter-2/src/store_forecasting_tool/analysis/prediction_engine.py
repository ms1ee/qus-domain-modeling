"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity to platform subsidy).

Daily volume fluctuation for weekdays, weekends and holidays is produced by an
STL-style decomposition (centered moving-average trend, periodic weekly seasonal
component, residual) implemented with pandas.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import pandas as pd

from ..core.project_models import Project

DEFAULT_PARAMETERS: Dict[str, float] = {
    "platform_subsidy_rate": 0.05,
    "price_elasticity_coefficient": 1.5,
    "category_influence_factor": 1.0,
}

PARAMETER_LIMITS: Dict[str, Tuple[float, float]] = {
    "platform_subsidy_rate": (0.0, 0.5),
    "price_elasticity_coefficient": (0.0, 5.0),
    "category_influence_factor": (0.1, 3.0),
}

# Mutable runtime settings that the CLI can adjust.
PREDICTION_PARAMETERS: Dict[str, float] = dict(DEFAULT_PARAMETERS)

BASE_ORDER_CONVERSION_RATE = 0.60

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "commercial district": 1.20,
    "office district": 1.10,
    "residential district": 0.90,
    "university district": 1.05,
    "tourist district": 1.30,
    "transport hub": 1.25,
    "mixed": 1.00,
}

CATEGORY_APPEAL_KEYWORDS: Tuple[Tuple[str, float], ...] = (
    ("drink", 1.10),
    ("beverage", 1.10),
    ("dessert", 1.05),
    ("snack", 0.90),
)

# Monday .. Sunday multipliers used to synthesize the daily fluctuation series.
DAY_OF_WEEK_PATTERN: Tuple[float, ...] = (1.00, 0.98, 1.00, 1.03, 1.12, 1.25, 1.15)
HOLIDAY_MULTIPLIER = 1.35
HOLIDAY_DAY_INDICES = frozenset(range(14, 17))  # representative 3-day holiday window
SERIES_START = "2024-01-01"  # a Monday
SERIES_DAYS = 28
STL_PERIOD = 7


def set_prediction_parameter(name: str, value: float) -> None:
    """Update a runtime prediction parameter after range checking."""
    if name not in PARAMETER_LIMITS:
        raise KeyError(f"unknown prediction parameter: {name}")
    low, high = PARAMETER_LIMITS[name]
    numeric = float(value)
    if not low <= numeric <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    PREDICTION_PARAMETERS[name] = numeric


def get_prediction_parameters() -> Dict[str, float]:
    return dict(PREDICTION_PARAMETERS)


def reset_prediction_parameters() -> None:
    PREDICTION_PARAMETERS.clear()
    PREDICTION_PARAMETERS.update(DEFAULT_PARAMETERS)


def location_exposure_factor(business_circle_type: str) -> float:
    return LOCATION_EXPOSURE_FACTORS.get(str(business_circle_type).strip().lower(), 1.0)


def _category_appeal(name: str) -> float:
    lowered = name.lower()
    for keyword, appeal in CATEGORY_APPEAL_KEYWORDS:
        if keyword in lowered:
            return appeal
    return 1.0


def category_match(categories: Dict[str, float]) -> float:
    """Proportion-weighted category appeal (normalized by total proportion)."""
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(ratio * _category_appeal(name) for name, ratio in categories.items())
    return weighted / total


def forecast_orders(project: Project, params: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """Run the three-tier conversion chain and return the average daily orders."""
    settings = dict(PREDICTION_PARAMETERS)
    if params:
        settings.update(params)
    subsidy = float(settings["platform_subsidy_rate"])
    elasticity = float(settings["price_elasticity_coefficient"])
    category_influence = float(settings["category_influence_factor"])

    location_factor = location_exposure_factor(project.business_circle_type)
    exposure = project.daily_customers * location_factor

    cat_match = category_match(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * cat_match * category_influence)
    in_store_visitors = exposure * in_store_rate

    # Subsidy lowers the customer unit price; price elasticity converts this
    # into a demand uplift on the base order conversion rate.
    order_rate = min(1.0, BASE_ORDER_CONVERSION_RATE * (1.0 + elasticity * subsidy))
    effective_price = project.avg_item_price * (1.0 - subsidy)

    predicted_orders = in_store_visitors * order_rate
    return {
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match": cat_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_visitors": in_store_visitors,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity_coefficient": elasticity,
        "category_influence_factor": category_influence,
        "effective_unit_price": effective_price,
        "predicted_daily_orders": predicted_orders,
    }


def build_daily_series(base_orders: float) -> pd.Series:
    """Synthesize a daily order series with weekly and holiday fluctuation."""
    values: List[float] = []
    for i in range(SERIES_DAYS):
        value = base_orders * DAY_OF_WEEK_PATTERN[i % 7]
        if i in HOLIDAY_DAY_INDICES:
            value *= HOLIDAY_MULTIPLIER
        values.append(value)
    index = pd.date_range(start=SERIES_START, periods=SERIES_DAYS, freq="D")
    return pd.Series(values, index=index, dtype=float)


def decompose_series(values: pd.Series, period: int = STL_PERIOD) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """STL-style additive decomposition: trend, periodic seasonal, residual."""
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values - trend
    positions = pd.Series([i % period for i in range(len(values))], index=values.index)
    seasonal_raw = detrended.groupby(positions).transform("mean")
    seasonal = seasonal_raw - seasonal_raw.mean()
    residual = values - trend - seasonal
    return trend, seasonal, residual


def _day_type(index: int, timestamp: pd.Timestamp) -> str:
    if index in HOLIDAY_DAY_INDICES:
        return "holiday"
    if timestamp.dayofweek >= 5:
        return "weekend"
    return "weekday"


def period_volume_profile(base_orders: float) -> Tuple[Dict[str, float], List[float]]:
    """Average daily orders per period type and the weekly seasonal pattern."""
    series = build_daily_series(base_orders)
    trend, seasonal, _ = decompose_series(series)
    adjusted = trend + seasonal
    labels = pd.Series(
        [_day_type(i, ts) for i, ts in enumerate(series.index)],
        index=series.index,
    )
    means = adjusted.groupby(labels).mean()
    volumes = {t: round(float(means.get(t, 0.0)), 2) for t in ("weekday", "weekend", "holiday")}
    by_dow = seasonal.groupby(series.index.dayofweek).mean()
    pattern = [round(float(by_dow.get(d, 0.0)), 2) for d in range(7)]
    return volumes, pattern


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and period-based volume fluctuation."""
    forecast = forecast_orders(project)
    volumes, pattern = period_volume_profile(forecast["predicted_daily_orders"])
    result = dict(forecast)
    result["period_volumes"] = volumes
    result["weekly_seasonal_pattern"] = pattern
    return result
