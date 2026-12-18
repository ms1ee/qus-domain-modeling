"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy)
Fluctuation curves for weekday, weekend and holiday periods are derived with
an STL-style decomposition (see ``stl_decompose``).
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Sequence

import pandas as pd

from ..core.constants import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    SETTING_CATEGORY_INFLUENCE,
    SETTING_PRICE_ELASTICITY,
    SETTING_SUBSIDY_RATE,
)
from ..core.project_models import Project

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "business": 1.15,
    "office": 1.10,
    "mixed": 1.00,
    "university": 1.05,
    "campus": 1.05,
    "residential": 0.95,
    "community": 0.95,
}
DEFAULT_EXPOSURE_FACTOR = 1.0
BASE_IN_STORE_CONVERSION = 0.25
CATEGORY_MATCH_BONUS = 0.25
HOLIDAY_UPLIFT = 1.25
STL_PERIOD = 7
HISTORY_WEEKS = 8
RANDOM_SEED = 20240601
NOISE_LEVEL = 0.03
# Typical weekly demand pattern, Monday .. Sunday (multiplicative)
WEEKDAY_PATTERN = (0.92, 0.90, 0.94, 0.97, 1.06, 1.18, 1.12)
WEEKDAY_INDICES = (0, 1, 2, 3, 4)
WEEKEND_INDICES = (5, 6)


def exposure_factor(business_circle_type: str) -> float:
    """Location exposure multiplier based on business district type keywords."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return DEFAULT_EXPOSURE_FACTOR


def category_match_score(categories: Dict[str, float]) -> float:
    """Evenness (normalized entropy, 0..1) of the category mix as a match proxy."""
    values = [float(v) for v in categories.values() if float(v) > 0]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return 0.0
    probabilities = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probabilities)
    return max(0.0, min(1.0, entropy / math.log(len(probabilities))))


def in_store_conversion_rate(categories: Dict[str, float]) -> float:
    """In-store conversion rate driven by category match."""
    return BASE_IN_STORE_CONVERSION + CATEGORY_MATCH_BONUS * category_match_score(categories)


def price_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a platform subsidy using a constant-elasticity model.

    The subsidy lowers the customer unit price by ``subsidy_rate``; with price
    elasticity ``e`` the demand multiplier is ``(1 - s) ** (-e)``.
    """
    subsidy = min(max(subsidy_rate, 0.0), 0.99)
    return (1.0 - subsidy) ** (-elasticity)


def order_conversion_rate(conversion_rate: float, subsidy_rate: float, elasticity: float) -> float:
    """Order conversion rate adjusted by price sensitivity."""
    return min(max(conversion_rate, 0.0) * price_demand_multiplier(subsidy_rate, elasticity), 1.0)


def stl_decompose(values: Sequence[float], period: int = STL_PERIOD, iterations: int = 3) -> Dict[str, List[float]]:
    """Additive STL-style decomposition (simplified).

    Iteratively estimates the trend with a centered moving average of one
    period (followed by a 3-point smoothing) and the seasonal component by
    averaging detrended values per cycle position (cycle-subseries smoothing).
    """
    series = pd.Series([float(v) for v in values], dtype=float)
    n = len(series)
    if n < 2 * period:
        raise ValueError("at least two full seasonal periods are required")

    cycle = [i % period for i in range(n)]
    trend = series.rolling(period, center=True, min_periods=1).mean()
    profile = pd.Series(0.0, index=range(period))
    seasonal = pd.Series(0.0, index=series.index)

    for _ in range(iterations):
        detrended = series - trend
        cycle_means = detrended.groupby(cycle).mean()
        profile = cycle_means - cycle_means.mean()
        seasonal = pd.Series([float(profile.loc[c]) for c in cycle], index=series.index)
        deseasonalized = series - seasonal
        trend = (
            deseasonalized.rolling(period, center=True, min_periods=1).mean()
            .rolling(3, center=True, min_periods=1).mean()
        )

    remainder = series - trend - seasonal
    return {
        "trend": [float(v) for v in trend.tolist()],
        "seasonal": [float(v) for v in seasonal.tolist()],
        "remainder": [float(v) for v in remainder.tolist()],
        "profile": [float(profile.loc[k]) for k in range(period)],
    }


def _synthetic_history(level: float, weeks: int = HISTORY_WEEKS, seed: int = RANDOM_SEED) -> List[float]:
    """Build a deterministic daily order history around ``level``."""
    rng = random.Random(seed)
    history: List[float] = []
    for day in range(weeks * 7):
        growth = 1.0 + 0.002 * day
        noise = 1.0 + rng.uniform(-NOISE_LEVEL, NOISE_LEVEL)
        history.append(level * WEEKDAY_PATTERN[day % 7] * growth * noise)
    return history


def build_fluctuation_curves(predicted_daily_orders: float) -> Dict[str, List[float]]:
    """Return expected daily orders for weekday, weekend and holiday periods."""
    if predicted_daily_orders <= 0:
        return {"weekday": [0.0] * len(WEEKDAY_INDICES),
                "weekend": [0.0] * len(WEEKEND_INDICES),
                "holiday": [0.0] * len(WEEKEND_INDICES)}

    history = _synthetic_history(predicted_daily_orders)
    decomposition = stl_decompose(history, period=STL_PERIOD)
    level = sum(history) / len(history)
    ratios = [max(0.05, 1.0 + decomposition["profile"][k] / level) for k in range(STL_PERIOD)]

    weekday = [round(predicted_daily_orders * ratios[k], 2) for k in WEEKDAY_INDICES]
    weekend = [round(predicted_daily_orders * ratios[k], 2) for k in WEEKEND_INDICES]
    holiday = [round(predicted_daily_orders * ratios[k] * HOLIDAY_UPLIFT, 2) for k in WEEKEND_INDICES]
    return {"weekday": weekday, "weekend": weekend, "holiday": holiday}


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and fluctuation curves for a project."""
    subsidy_rate = project.setting(SETTING_SUBSIDY_RATE, DEFAULT_PLATFORM_SUBSIDY_RATE)
    elasticity = project.setting(SETTING_PRICE_ELASTICITY, DEFAULT_PRICE_ELASTICITY)
    category_factor = project.setting(SETTING_CATEGORY_INFLUENCE, DEFAULT_CATEGORY_INFLUENCE_FACTOR)

    exposure = float(project.daily_customers) * exposure_factor(project.business_circle_type)
    in_store = in_store_conversion_rate(project.categories)
    order_conv = order_conversion_rate(float(project.conversion_rate), subsidy_rate, elasticity)
    predicted = max(0.0, exposure * in_store * order_conv * category_factor)
    predicted = round(predicted, 2)

    subsidy_price = float(project.avg_item_price) * (1.0 - min(max(subsidy_rate, 0.0), 0.99))
    curves = build_fluctuation_curves(predicted)

    return {
        "exposure": round(exposure, 2),
        "in_store_conversion_rate": round(in_store, 4),
        "order_conversion_rate": round(order_conv, 4),
        "platform_subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": elasticity,
        "subsidy_adjusted_unit_price": round(subsidy_price, 2),
        "category_influence_factor": category_factor,
        "predicted_daily_orders": predicted,
        "decomposition_method": "STL",
        "fluctuation_curves": curves,
    }
