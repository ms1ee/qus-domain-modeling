"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor)  ->  in-store conversion (category match)
    ->  order conversion (price sensitivity with platform subsidy)

Time-period fluctuation curves (weekday / weekend / holiday) are derived with a
simplified STL-style decomposition (trend + seasonal + residual) implemented with
pandas and numpy.
"""

from __future__ import annotations

import math
import random

import numpy as np
import pandas as pd

from ..core.project_models import Project, normalize_categories

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0
BASE_ORDER_CONVERSION = 0.60
HOLIDAY_UPLIFT = 1.30
STL_PERIOD = 7
STL_ITERATIONS = 3
HISTORY_WEEKS = 8
RANDOM_SEED = 20240101
WEEKDAY_LABELS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_SHAPE: tuple[float, ...] = (1.00, 1.00, 1.00, 1.00, 1.08, 1.25, 1.20)

LOCATION_EXPOSURE_FACTORS: dict[str, float] = {
    "core commercial": 1.20,
    "transport hub": 1.25,
    "tourist": 1.15,
    "commercial": 1.10,
    "university": 1.10,
    "office": 1.05,
    "mixed": 1.05,
    "residential": 0.95,
    "suburban": 0.90,
}


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_EXPOSURE_FACTORS.get(key, 1.0)


def category_match_score(categories: dict[str, float]) -> float:
    """Category match multiplier in [0.85, 1.15] based on category diversity."""
    ratios = [p for p in normalize_categories(categories).values() if p > 0]
    if len(ratios) <= 1:
        return 0.85
    entropy = -sum(p * math.log(p) for p in ratios)
    diversity = entropy / math.log(len(ratios))
    return 0.85 + 0.30 * diversity


def decompose_stl_like(series: pd.Series, period: int = STL_PERIOD, iterations: int = STL_ITERATIONS) -> pd.DataFrame:
    """Simplified STL-style additive decomposition.

    Iteratively estimates a centred moving-average trend and a periodic seasonal
    component (mean detrended value per position in the cycle). Returns a frame
    with columns: observed, trend, seasonal, resid.
    """
    values = series.astype(float).reset_index(drop=True).to_numpy()
    n = len(values)
    if n < 2 * period:
        raise ValueError("Series is too short for the requested seasonal period.")
    positions = np.arange(n) % period
    seasonal = np.zeros(n)
    trend = np.zeros(n)
    for _ in range(iterations):
        deseasoned = values - seasonal
        trend = (
            pd.Series(deseasoned)
            .rolling(window=period, center=True, min_periods=1)
            .mean()
            .to_numpy()
        )
        detrended = values - trend
        pattern = np.array(
            [detrended[positions == p].mean() if np.any(positions == p) else 0.0 for p in range(period)]
        )
        pattern -= pattern.mean()
        seasonal = pattern[positions]
    resid = values - trend - seasonal
    return pd.DataFrame({"observed": values, "trend": trend, "seasonal": seasonal, "resid": resid})


def _simulate_order_history(base_orders: float) -> pd.Series:
    """Create a deterministic synthetic weekly order history around the base level."""
    rng = random.Random(RANDOM_SEED)
    values = []
    for i in range(HISTORY_WEEKS * 7):
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(base_orders * WEEKDAY_SHAPE[i % 7] * noise)
    return pd.Series(values)


def fluctuation_profile(base_orders: float) -> dict:
    """Order fluctuation curves for weekdays, weekends and holidays."""
    history = _simulate_order_history(base_orders)
    decomposition = decompose_stl_like(history, STL_PERIOD)
    level = float(history.mean()) if history.mean() > 0 else 1.0
    seasonal_by_day = decomposition["seasonal"].iloc[:STL_PERIOD].to_numpy()
    factors = 1.0 + seasonal_by_day / level
    factors = factors / factors.mean()

    weekday_factor = float(np.mean(factors[:5]))
    weekend_factor = float(np.mean(factors[5:7]))
    holiday_factor = weekend_factor * HOLIDAY_UPLIFT

    daily_factors = {label: float(f) for label, f in zip(WEEKDAY_LABELS, factors)}
    period_factors = {
        "weekday": weekday_factor,
        "weekend": weekend_factor,
        "holiday": holiday_factor,
    }
    return {
        "daily_factors": daily_factors,
        "daily_orders": {label: base_orders * f for label, f in daily_factors.items()},
        "period_factors": period_factors,
        "period_orders": {k: base_orders * v for k, v in period_factors.items()},
    }


def predict_daily_orders(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> dict:
    """Forecast average daily orders through the three-tier conversion chain.

    Optional keyword arguments expose the platform subsidy rate (default 5%),
    the price elasticity coefficient (default 1.5) and the category influence
    factor (default 1.0) for scenario simulation.
    """
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("Subsidy rate must be within [0, 1).")
    if price_elasticity < 0:
        raise ValueError("Price elasticity must not be negative.")
    if category_influence < 0:
        raise ValueError("Category influence factor must not be negative.")

    # Tier 1: exposure based on location factors.
    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    # Tier 2: in-store conversion based on category match.
    cat_match = category_match_score(project.categories)
    in_store_rate = min(1.0, project.conversion_rate * cat_match)

    # Tier 3: order conversion based on price sensitivity to subsidies.
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    demand_multiplier = 1.0 + price_elasticity * subsidy_rate
    order_conversion = min(1.0, BASE_ORDER_CONVERSION * demand_multiplier)

    predicted = exposure * in_store_rate * order_conversion * category_influence
    fluctuation = fluctuation_profile(predicted)

    return {
        "predicted_daily_orders": float(predicted),
        "customer_unit_price": float(customer_unit_price),
        "exposure": float(exposure),
        "location_factor": float(loc),
        "in_store_conversion_rate": float(in_store_rate),
        "category_match": float(cat_match),
        "order_conversion_rate": float(order_conversion),
        "demand_multiplier": float(demand_multiplier),
        "subsidy_rate": float(subsidy_rate),
        "price_elasticity": float(price_elasticity),
        "category_influence": float(category_influence),
        "fluctuation": fluctuation,
        "period_factors": fluctuation["period_factors"],
    }
