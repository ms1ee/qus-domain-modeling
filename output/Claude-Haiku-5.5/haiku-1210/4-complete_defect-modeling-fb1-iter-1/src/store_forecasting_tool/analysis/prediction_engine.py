"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity under platform subsidy).

Fluctuation curves (weekday / weekend / holiday) are produced by an STL-style
seasonal-trend decomposition of a synthetic 8-week daily history built from the
predicted order volume.
"""

from __future__ import annotations

import random
from typing import Any, Dict, List, Mapping, Tuple

import pandas as pd

from ..core.project_models import Project

DAYS_PER_MONTH = 30
ORDER_CONVERSION_BASE = 0.60

EXPOSURE_FACTORS: Dict[str, float] = {
    "office": 1.20,
    "residential": 1.00,
    "university": 1.30,
    "shopping_mall": 1.40,
    "tourist": 1.25,
    "transport_hub": 1.35,
    "street": 0.90,
}

# Mon..Sun multiplicative weekly pattern used to synthesize history.
WEEKLY_PATTERN: Tuple[float, ...] = (0.90, 0.92, 0.94, 0.96, 1.08, 1.20, 1.10)
HOLIDAY_DAYS: Tuple[int, ...] = (31, 32, 33)
HOLIDAY_BOOST: Tuple[float, ...] = (1.30, 1.50, 1.25)
HISTORY_WEEKS = 8
HISTORY_SEED = 20240101
STL_PERIOD = 7
WEEKDAY_POSITIONS: Tuple[int, ...] = (0, 1, 2, 3, 4)
WEEKEND_POSITIONS: Tuple[int, ...] = (5, 6)


def location_factor(circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(circle_type).strip().lower().replace(" ", "_")
    return EXPOSURE_FACTORS.get(key, 1.0)


def category_match_factor(categories: Mapping[str, float], influence: Mapping[str, float]) -> float:
    """Weighted influence factor of the category composition (1.0 by default)."""
    total = sum(float(v) for v in categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(float(ratio) * float(influence.get(name, 1.0)) for name, ratio in categories.items())
    return max(0.0, weighted / total)


def price_demand_effect(subsidy_rate: float, elasticity: float) -> Tuple[float, float]:
    """Return (customer price factor, demand multiplier) under a platform subsidy."""
    price_factor = 1.0 - subsidy_rate
    demand_multiplier = 1.0 + elasticity * subsidy_rate
    return price_factor, demand_multiplier


def build_synthetic_history(base_orders: float) -> pd.Series:
    """Build an 8-week daily order history starting on a Monday."""
    rng = random.Random(HISTORY_SEED)
    values: List[float] = []
    for day in range(HISTORY_WEEKS * 7):
        value = base_orders * WEEKLY_PATTERN[day % 7]
        if day in HOLIDAY_DAYS:
            value *= HOLIDAY_BOOST[HOLIDAY_DAYS.index(day)]
        value *= 1.0 + rng.uniform(-0.02, 0.02)
        values.append(value)
    return pd.Series(values, name="orders")


def stl_decompose(values: pd.Series, period: int = STL_PERIOD, iterations: int = 3) -> pd.DataFrame:
    """STL-style additive decomposition into trend, seasonal and residual parts.

    The trend is a double centered moving average; the seasonal component is the
    mean detrended value per position in the cycle, re-estimated iteratively.
    """
    y = pd.Series(values, dtype=float).reset_index(drop=True)
    positions = pd.Series([i % period for i in range(len(y))], index=y.index)
    seasonal = pd.Series(0.0, index=y.index)
    trend = y.copy()
    for _ in range(iterations):
        deseasonalised = y - seasonal
        trend = deseasonalised.rolling(window=period, center=True, min_periods=1).mean()
        trend = trend.rolling(window=period, center=True, min_periods=1).mean()
        detrended = y - trend
        profile = detrended.groupby(positions).mean()
        profile = profile - profile.mean()
        seasonal = pd.Series(positions.map(profile).astype(float).values, index=y.index)
    residual = y - trend - seasonal
    return pd.DataFrame({"observed": y, "trend": trend, "seasonal": seasonal, "resid": residual})


def build_fluctuation_curves(base_orders: float) -> Dict[str, List[float]]:
    """Daily order values for weekday, weekend and holiday periods (scaled to base_orders)."""
    if base_orders <= 0:
        return {"weekday": [0.0] * len(WEEKDAY_POSITIONS),
                "weekend": [0.0] * len(WEEKEND_POSITIONS),
                "holiday": [0.0] * len(HOLIDAY_DAYS)}

    history = build_synthetic_history(base_orders)
    decomposition = stl_decompose(history)
    level = float(decomposition["trend"].mean())
    profile = [float(decomposition["seasonal"].iloc[i]) for i in range(STL_PERIOD)]
    holiday_residual = float(decomposition["resid"].iloc[list(HOLIDAY_DAYS)].mean())
    scale = base_orders / level if level > 0 else 1.0
    holiday_positions = tuple(day % STL_PERIOD for day in HOLIDAY_DAYS)

    def scaled(value: float) -> float:
        return round(max(0.0, value * scale), 2)

    return {
        "weekday": [scaled(level + profile[p]) for p in WEEKDAY_POSITIONS],
        "weekend": [scaled(level + profile[p]) for p in WEEKEND_POSITIONS],
        "holiday": [scaled(level + profile[p] + holiday_residual) for p in holiday_positions],
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders and the customer unit price for a project."""
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    match = category_match_factor(project.categories, project.category_influence or {})
    in_store = min(1.0, project.conversion_rate * match)

    price_factor, demand_multiplier = price_demand_effect(project.subsidy_rate, project.price_elasticity)
    order_conversion = min(1.0, ORDER_CONVERSION_BASE * demand_multiplier)

    predicted_orders = exposure * in_store * order_conversion
    customer_unit_price = project.avg_item_price * price_factor

    return {
        "location_factor": round(loc, 4),
        "exposure": round(exposure, 2),
        "category_match_factor": round(match, 4),
        "in_store_conversion_rate": round(in_store, 4),
        "order_conversion_rate": round(order_conversion, 4),
        "subsidy_rate": round(project.subsidy_rate, 4),
        "price_elasticity": round(project.price_elasticity, 4),
        "demand_multiplier": round(demand_multiplier, 4),
        "customer_unit_price": round(customer_unit_price, 2),
        "predicted_daily_orders": round(predicted_orders, 2),
        "fluctuation_curves": build_fluctuation_curves(predicted_orders),
    }
