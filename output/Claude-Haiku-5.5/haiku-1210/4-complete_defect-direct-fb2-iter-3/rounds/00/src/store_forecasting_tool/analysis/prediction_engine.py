"""Three-tier order volume forecasting with STL-style fluctuation curves."""

from __future__ import annotations

import random
from typing import Dict, List

import pandas as pd

from ..core.project_models import Project

BASE_ORDER_CONVERSION = 0.35
HOLIDAY_MULTIPLIER = 1.3
SEASON_PERIOD = 7
SYNTHETIC_WEEKS = 8
RANDOM_SEED = 42
WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKLY_PROFILE = [0.92, 0.92, 0.94, 0.98, 1.08, 1.22, 1.16]

# Exposure multipliers by business circle type (location factor).
LOCATION_FACTORS: Dict[str, float] = {
    "commercial street": 1.2,
    "business district": 1.2,
    "office": 1.1,
    "university": 1.15,
    "residential": 1.0,
    "community": 1.0,
    "transport hub": 1.3,
    "tourist": 1.25,
    "mall": 1.25,
}

# Appeal of category types used in the category match score.
CATEGORY_APPEAL: Dict[str, float] = {
    "drink": 1.05,
    "beverage": 1.05,
    "dessert": 1.1,
    "snack": 1.05,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier for a business circle type."""
    return LOCATION_FACTORS.get(business_circle_type.strip().lower(), 1.0)


def category_match_score(categories: Dict[str, float]) -> float:
    """Weighted category appeal score, clamped to [0.5, 1.5]."""
    total = sum(max(v, 0.0) for v in categories.values())
    if total <= 0:
        return 1.0
    score = sum(
        max(v, 0.0) * CATEGORY_APPEAL.get(k.strip().lower(), 1.0)
        for k, v in categories.items()
    ) / total
    return min(1.5, max(0.5, score))


def stl_decompose(series, period: int = SEASON_PERIOD) -> pd.DataFrame:
    """Simplified STL-style additive decomposition.

    Trend: centered moving average over one seasonal period.
    Seasonal: mean detrended value per position in the cycle, centred on zero.
    Residual: observed - trend - seasonal.
    """
    values = pd.Series(series, dtype=float).reset_index(drop=True)
    if len(values) < 2 * period:
        raise ValueError("At least two full seasonal periods are required for decomposition.")

    trend = values.rolling(window=period, center=True, min_periods=period).mean()
    trend = trend.interpolate(limit_direction="both").bfill().ffill()

    detrended = values - trend
    position = pd.Series([i % period for i in range(len(values))], dtype=int)
    seasonal_means = detrended.groupby(position).mean()
    seasonal_means = seasonal_means - seasonal_means.mean()
    seasonal = position.map(seasonal_means).astype(float)
    residual = values - trend - seasonal

    return pd.DataFrame(
        {
            "observed": values,
            "trend": trend,
            "seasonal": seasonal,
            "residual": residual,
            "position": position,
        }
    )


def _synthetic_history() -> pd.Series:
    """Deterministic synthetic daily order history with a weekly pattern."""
    rng = random.Random(RANDOM_SEED)
    values = [
        100.0 * WEEKLY_PROFILE[i % 7] * (1.0 + rng.uniform(-0.03, 0.03))
        for i in range(SYNTHETIC_WEEKS * 7)
    ]
    return pd.Series(values)


def _weekly_indices() -> List[float]:
    """Day-of-week fluctuation indices (Mon..Sun), averaging 1.0 over a week."""
    decomposed = stl_decompose(_synthetic_history(), SEASON_PERIOD)
    level = float(decomposed["observed"].mean())
    seasonal = decomposed.groupby("position")["seasonal"].mean()
    raw = [(level + float(seasonal.loc[i])) / level for i in range(SEASON_PERIOD)]
    mean = sum(raw) / len(raw)
    return [value / mean for value in raw]


def predict_daily_orders(project: Project) -> Dict[str, object]:
    """Forecast average daily orders through exposure, in-store and order conversion stages."""
    loc = location_factor(project.business_circle_type)
    exposure = max(project.daily_customers, 0.0) * loc

    cat_match = category_match_score(project.categories) * project.category_influence_factor
    in_store = min(1.0, max(project.conversion_rate, 0.0) * cat_match)

    subsidy = min(max(project.subsidy_rate, 0.0), 0.95)
    effective_price = project.avg_item_price * (1.0 - subsidy)
    price_ratio = project.avg_item_price / effective_price if effective_price > 0 else 1.0
    order_conv = min(1.0, BASE_ORDER_CONVERSION * price_ratio ** project.price_elasticity)

    daily_orders = exposure * in_store * order_conv

    indices = _weekly_indices()
    weekday_index = sum(indices[:5]) / 5.0
    weekend_index = sum(indices[5:]) / 2.0

    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match": cat_match,
        "in_store_conversion": in_store,
        "subsidy_rate": subsidy,
        "effective_price": effective_price,
        "price_ratio": price_ratio,
        "order_conversion": order_conv,
        "daily_orders": daily_orders,
        "weekday_index": weekday_index,
        "weekend_index": weekend_index,
        "holiday_multiplier": HOLIDAY_MULTIPLIER,
        "weekday_orders": daily_orders * weekday_index,
        "weekend_orders": daily_orders * weekend_index,
        "holiday_orders": daily_orders * HOLIDAY_MULTIPLIER,
        "weekly_curve": {
            name: daily_orders * indices[i] for i, name in enumerate(WEEKDAY_NAMES)
        },
    }
