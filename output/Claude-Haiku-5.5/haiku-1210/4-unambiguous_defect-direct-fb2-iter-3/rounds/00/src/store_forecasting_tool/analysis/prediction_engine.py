"""Three-tier order volume forecasting with an STL-style seasonal decomposition.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity to platform subsidy).
"""

from __future__ import annotations

import random
from typing import Any

import pandas as pd

from ..core.project_models import Project
from .assumptions import (
    ASSUMPTIONS,
    BASE_ORDER_CONVERSION,
    DEFAULT_LOCATION_FACTOR,
    HOLIDAY_DATES,
    LOCATION_FACTORS,
)

WEEKLY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.10, 1.25, 1.20)  # Mon..Sun
HISTORY_START = "2024-01-01"
HISTORY_WEEKS = 8
HISTORY_SEED = 2024
HISTORY_NOISE = 0.05
HOLIDAY_UPLIFT = 1.35
SEASON_PERIOD = 7
DECOMPOSITION_ITERATIONS = 3
CATEGORY_BASE_MULTIPLIER = 0.85
CATEGORY_DIVERSITY_RANGE = 0.30


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_diversity(categories: dict[str, float]) -> float:
    """Normalised category diversity score in [0, 1] (1 - HHI, rescaled)."""
    ratios = [float(v) for v in categories.values() if float(v) > 0]
    count = len(ratios)
    if count <= 1:
        return 0.0
    total = sum(ratios)
    shares = [r / total for r in ratios]
    concentration = sum(s * s for s in shares)
    return max(0.0, min(1.0, (1.0 - concentration) / (1.0 - 1.0 / count)))


def stl_decompose(series: pd.Series, period: int = SEASON_PERIOD) -> dict[str, Any]:
    """STL-style decomposition: iterated moving-average trend plus weekly seasonal profile."""
    weekday = series.index.dayofweek
    seasonal = pd.Series(0.0, index=series.index)
    trend = series.copy()
    profile = pd.Series(0.0, index=range(period))
    for _ in range(DECOMPOSITION_ITERATIONS):
        deseasonalised = series - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        detrended = series - trend
        profile = detrended.groupby(weekday).mean().reindex(range(period)).fillna(0.0)
        profile = profile - profile.mean()
        seasonal = pd.Series([float(profile.loc[d]) for d in weekday], index=series.index)
    remainder = series - trend - seasonal
    return {"trend": trend, "seasonal": seasonal, "remainder": remainder, "profile": profile}


def _synthetic_history(base_level: float) -> tuple[pd.Series, set[pd.Timestamp]]:
    """Deterministic daily order history implied by the base forecast."""
    rng = random.Random(HISTORY_SEED)
    dates = pd.date_range(HISTORY_START, periods=7 * HISTORY_WEEKS, freq="D")
    holidays = {pd.Timestamp(d) for d in HOLIDAY_DATES}
    values = []
    for ts in dates:
        value = base_level * WEEKLY_PATTERN[ts.dayofweek]
        value *= 1.0 + rng.uniform(-HISTORY_NOISE, HISTORY_NOISE)
        if ts in holidays:
            value *= HOLIDAY_UPLIFT
        values.append(value)
    return pd.Series(values, index=dates, name="orders"), holidays


def _holiday_factor(series: pd.Series, trend: pd.Series, holidays: set[pd.Timestamp]) -> float:
    mask = series.index.isin(list(holidays))
    if not mask.any():
        return 1.0
    ratio = series / trend
    value = float(ratio[mask].mean())
    return value if value > 0 else 1.0


def _period_curves(base: float) -> dict[str, Any]:
    if base <= 0:
        return {
            "weekly_curve": [0.0] * 7,
            "period_orders": {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0},
            "period_factors": {"weekday": 1.0, "weekend": 1.0, "holiday": 1.0},
        }
    series, holidays = _synthetic_history(base)
    decomposition = stl_decompose(series)
    level = float(series.mean())
    profile = decomposition["profile"]
    day_factors = [1.0 + float(profile.loc[d]) / level for d in range(SEASON_PERIOD)]
    weekday_factor = sum(day_factors[:5]) / 5.0
    weekend_factor = sum(day_factors[5:]) / 2.0
    holiday_factor = _holiday_factor(series, decomposition["trend"], holidays)
    return {
        "weekly_curve": [base * f for f in day_factors],
        "period_orders": {
            "weekday": base * weekday_factor,
            "weekend": base * weekend_factor,
            "holiday": base * holiday_factor,
        },
        "period_factors": {
            "weekday": weekday_factor,
            "weekend": weekend_factor,
            "holiday": holiday_factor,
        },
    }


def predict_daily_orders(project: Project) -> dict[str, Any]:
    """Predict average daily orders and period-specific order curves."""
    location = get_location_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * location

    diversity = category_diversity(project.categories)
    category_multiplier = (
        CATEGORY_BASE_MULTIPLIER + CATEGORY_DIVERSITY_RANGE * diversity
    ) * ASSUMPTIONS.category_factor
    in_store_rate = _clamp(project.conversion_rate * category_multiplier)

    subsidy = ASSUMPTIONS.subsidy_rate
    demand_multiplier = 1.0 + ASSUMPTIONS.price_elasticity * subsidy
    order_rate = _clamp(BASE_ORDER_CONVERSION * demand_multiplier)
    effective_price = project.avg_item_price * (1.0 - subsidy)

    predicted = exposure * in_store_rate * order_rate
    curves = _period_curves(predicted)

    return {
        "location_factor": location,
        "exposure": exposure,
        "category_match_score": diversity,
        "category_multiplier": category_multiplier,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": ASSUMPTIONS.price_elasticity,
        "demand_multiplier": demand_multiplier,
        "base_item_price": project.avg_item_price,
        "effective_unit_price": effective_price,
        "predicted_daily_orders": predicted,
        "weekly_curve": curves["weekly_curve"],
        "period_orders": curves["period_orders"],
        "period_factors": curves["period_factors"],
    }
