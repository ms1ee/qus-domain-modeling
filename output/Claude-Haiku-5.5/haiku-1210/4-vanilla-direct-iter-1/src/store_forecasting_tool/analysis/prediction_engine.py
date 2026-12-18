"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)

Time-period fluctuation curves are produced by an STL-style decomposition
(trend + seasonal + residual) of a deterministic synthetic order history.
"""

from __future__ import annotations

import random
from datetime import date
from typing import Dict, List, Sequence, Tuple

import pandas as pd

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_ORDER_CONVERSION = 0.85

HISTORY_START = date(2024, 1, 1)
HISTORY_DAYS = 84  # 12 weeks
HISTORY_SEED = 42
HISTORY_NOISE_STD = 0.04
HOLIDAY_BOOST = 1.25
HOLIDAY_DATES = frozenset(
    {
        date(2024, 1, 1),
        date(2024, 2, 10),
        date(2024, 2, 11),
        date(2024, 2, 12),
        date(2024, 3, 8),
    }
)
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

# (keywords, exposure factor, weekly demand profile Mon..Sun)
LOCATION_PROFILES: List[Tuple[Tuple[str, ...], float, List[float]]] = [
    (("cbd", "office", "business", "commercial"), 1.20, [1.05, 1.05, 1.05, 1.05, 1.10, 0.85, 0.80]),
    (("transport", "station", "hub", "airport"), 1.25, [1.00, 1.00, 1.00, 1.00, 1.05, 1.05, 1.00]),
    (("tourist", "scenic", "mall", "shopping", "entertainment"), 1.15,
     [0.85, 0.85, 0.90, 0.95, 1.05, 1.30, 1.20]),
    (("university", "campus", "school"), 1.10, [1.05, 1.05, 1.05, 1.05, 1.00, 0.80, 0.80]),
    (("residential", "community", "suburb"), 1.00, [0.95, 0.95, 0.97, 1.00, 1.05, 1.10, 1.00]),
]
DEFAULT_LOCATION: Tuple[float, List[float]] = (0.95, [0.98, 0.98, 1.00, 1.00, 1.03, 1.05, 1.00])

_SETTINGS: Dict[str, float] = {
    "subsidy_rate": DEFAULT_SUBSIDY_RATE,
    "price_elasticity": DEFAULT_PRICE_ELASTICITY,
    "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
}


def get_settings() -> dict:
    """Return the current forecast settings."""
    return dict(_SETTINGS)


def update_settings(
    subsidy_rate: float = None,
    price_elasticity: float = None,
    category_influence_factor: float = None,
) -> dict:
    """Update forecast settings; only non-None arguments are changed."""
    if subsidy_rate is not None:
        value = float(subsidy_rate)
        if not 0.0 <= value <= 0.5:
            raise ValueError("subsidy_rate must be within [0, 0.5]")
        _SETTINGS["subsidy_rate"] = value
    if price_elasticity is not None:
        value = float(price_elasticity)
        if not 0.0 <= value <= 5.0:
            raise ValueError("price_elasticity must be within [0, 5]")
        _SETTINGS["price_elasticity"] = value
    if category_influence_factor is not None:
        value = float(category_influence_factor)
        if not 0.1 <= value <= 3.0:
            raise ValueError("category_influence_factor must be within [0.1, 3.0]")
        _SETTINGS["category_influence_factor"] = value
    return get_settings()


def reset_settings() -> dict:
    """Restore default forecast settings."""
    _SETTINGS.update(
        {
            "subsidy_rate": DEFAULT_SUBSIDY_RATE,
            "price_elasticity": DEFAULT_PRICE_ELASTICITY,
            "category_influence_factor": DEFAULT_CATEGORY_INFLUENCE_FACTOR,
        }
    )
    return get_settings()


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _location_profile(business_type: str) -> Tuple[float, List[float]]:
    text = (business_type or "").lower()
    for keywords, factor, profile in LOCATION_PROFILES:
        if any(k in text for k in keywords):
            return factor, profile
    return DEFAULT_LOCATION


def _category_match_factor(categories: Dict[str, float], influence: float) -> float:
    """Category match based on menu diversity (1 - HHI), scaled by the influence factor."""
    ratios = [max(float(v), 0.0) for v in categories.values()]
    total = sum(ratios)
    n = len(ratios)
    diversity = 0.0
    if n > 1 and total > 0:
        shares = [r / total for r in ratios]
        hhi = sum(s * s for s in shares)
        diversity = _clamp((1.0 - hhi) / (1.0 - 1.0 / n), 0.0, 1.0)
    match = 0.90 + 0.20 * diversity
    return _clamp(match * influence, 0.5, 1.5)


def _normalized_profile(profile: Sequence[float]) -> List[float]:
    mean = sum(profile) / len(profile)
    return [p / mean for p in profile]


def _build_history(base_orders: float, profile: Sequence[float]) -> pd.Series:
    """Create a deterministic synthetic daily order history for decomposition."""
    rng = random.Random(HISTORY_SEED)
    index = pd.date_range(start=pd.Timestamp(HISTORY_START), periods=HISTORY_DAYS, freq="D")
    norm = _normalized_profile(profile)
    values = []
    for ts in index:
        boost = HOLIDAY_BOOST if ts.date() in HOLIDAY_DATES else 1.0
        noise = max(0.5, 1.0 + rng.gauss(0.0, HISTORY_NOISE_STD))
        values.append(base_orders * norm[ts.dayofweek] * boost * noise)
    return pd.Series(values, index=index, name="orders")


def stl_decompose(series: pd.Series, period: int = 7, iterations: int = 3) -> Dict[str, pd.Series]:
    """STL-style additive decomposition (series = trend + seasonal + residual).

    The trend is a centered moving average over one period; the seasonal
    component is the iteratively refined mean deviation for each weekday.
    """
    index = series.index
    dow = pd.Series(index.dayofweek, index=index)
    seasonal = pd.Series(0.0, index=index)
    trend = series.rolling(period, center=True, min_periods=1).mean()
    for _ in range(iterations):
        deseasoned = series - seasonal
        trend = deseasoned.rolling(period, center=True, min_periods=1).mean()
        detrended = series - trend
        means = detrended.groupby(dow).mean()
        means = means - means.mean()
        seasonal = dow.map(means).astype(float)
    residual = series - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def _decompose_orders(base_orders: float, profile: Sequence[float]) -> dict:
    """Derive weekday multipliers and holiday multiplier from the decomposition."""
    series = _build_history(base_orders, profile)
    index = series.index
    holiday_mask = pd.Series([ts.date() in HOLIDAY_DATES for ts in index], index=index)
    normal_mask = ~holiday_mask
    dow = pd.Series(index.dayofweek, index=index)
    result = stl_decompose(series)

    normal_level = float(series[normal_mask].mean())
    seasonal_means = (
        result["seasonal"][normal_mask].groupby(dow[normal_mask]).mean().reindex(range(7), fill_value=0.0)
    )
    raw = [1.0 + float(seasonal_means[d]) / normal_level for d in range(7)]
    mean_raw = sum(raw) / 7.0
    weekly_multipliers = [r / mean_raw for r in raw]

    holiday_days = series[holiday_mask]
    if len(holiday_days) > 0 and normal_level > 0:
        holiday_multiplier = _clamp(float(holiday_days.mean()) / normal_level, 0.5, 3.0)
    else:
        holiday_multiplier = 1.0

    return {
        "weekly_multipliers": weekly_multipliers,
        "holiday_multiplier": holiday_multiplier,
        "trend_mean": float(result["trend"].mean()),
        "seasonal_amplitude": float(result["seasonal"].abs().max()),
        "residual_std": float(result["residual"].std()),
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and time-period order curves for a project."""
    settings = get_settings()
    subsidy = settings["subsidy_rate"]
    elasticity = settings["price_elasticity"]
    influence = settings["category_influence_factor"]

    # Stage 1: exposure based on location factors
    exposure_factor, profile = _location_profile(project.business_circle_type)
    exposure = float(project.daily_customers) * exposure_factor

    # Stage 2: in-store conversion based on category match
    category_match = _category_match_factor(project.categories, influence)
    in_store_conversion = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    # Stage 3: order conversion based on price sensitivity to the platform subsidy
    price_uplift = 1.0 + elasticity * subsidy
    order_conversion = _clamp(BASE_ORDER_CONVERSION * price_uplift, 0.0, 1.0)

    base_orders = exposure * in_store_conversion * order_conversion
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)

    if base_orders > 0:
        decomposition = _decompose_orders(base_orders, profile)
    else:
        decomposition = {
            "weekly_multipliers": [1.0] * 7,
            "holiday_multiplier": 1.0,
            "trend_mean": 0.0,
            "seasonal_amplitude": 0.0,
            "residual_std": 0.0,
        }

    weekly_multipliers = decomposition["weekly_multipliers"]
    curve = [base_orders * m for m in weekly_multipliers]
    weekday_orders = sum(curve[:5]) / 5.0
    weekend_orders = sum(curve[5:]) / 2.0
    holiday_orders = base_orders * decomposition["holiday_multiplier"]

    return {
        "exposure_factor": exposure_factor,
        "exposure": exposure,
        "category_match_factor": category_match,
        "in_store_conversion_rate": in_store_conversion,
        "price_uplift": price_uplift,
        "order_conversion_rate": order_conversion,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": influence,
        "customer_unit_price": customer_unit_price,
        "base_daily_orders": base_orders,
        "predicted_daily_orders": base_orders,
        "weekday_daily_orders": weekday_orders,
        "weekend_daily_orders": weekend_orders,
        "holiday_daily_orders": holiday_orders,
        "weekly_curve": {label: value for label, value in zip(WEEKDAY_LABELS, curve)},
        "decomposition": {
            "trend_mean": decomposition["trend_mean"],
            "seasonal_amplitude": decomposition["seasonal_amplitude"],
            "residual_std": decomposition["residual_std"],
            "holiday_multiplier": decomposition["holiday_multiplier"],
        },
    }
