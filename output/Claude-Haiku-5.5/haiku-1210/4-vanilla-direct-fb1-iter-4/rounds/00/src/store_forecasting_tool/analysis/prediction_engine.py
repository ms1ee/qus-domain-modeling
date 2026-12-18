"""Three-tier order volume forecasting engine.

Chain:
  1. Exposure (location factor x customer flow)
  2. In-store conversion (category match)
  3. Order conversion (price sensitivity under platform subsidy, elasticity model)
Followed by a category influence factor and STL-based period curves.
"""
from __future__ import annotations

import random
from functools import lru_cache
from typing import Dict, Tuple

import pandas as pd

from ..core.constants import (
    BASE_IN_STORE_CONVERSION,
    CATEGORY_MATCH_MIN,
    CATEGORY_MATCH_SPAN,
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_LOCATION_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
    HOLIDAY_UPLIFT,
    LOCATION_FACTORS,
    WEEKDAY_NAMES,
)
from .stl import stl_decompose

SYNTHETIC_WEEKS = 52
SYNTHETIC_SEED = 20240101
SYNTHETIC_WEEK_PROFILE = (0.92, 0.94, 0.96, 1.00, 1.08, 1.18, 1.12)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    key = str(business_circle_type).strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_score(categories: Dict[str, float]) -> float:
    """Category match in [0.8, 1.2]: higher when the category mix is more diversified."""
    ratios = [max(0.0, float(v)) for v in categories.values()]
    total = sum(ratios)
    if total <= 0 or len(ratios) <= 1:
        return CATEGORY_MATCH_MIN
    shares = [r / total for r in ratios]
    diversity = 1.0 - sum(s * s for s in shares)
    max_diversity = 1.0 - 1.0 / len(shares)
    normalized = diversity / max_diversity if max_diversity > 0 else 0.0
    normalized = min(1.0, max(0.0, normalized))
    return CATEGORY_MATCH_MIN + CATEGORY_MATCH_SPAN * normalized


def subsidy_demand_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Constant-elasticity demand response to a price change of -subsidy_rate."""
    return (1.0 - subsidy_rate) ** (-elasticity)


def _make_synthetic_history() -> pd.Series:
    """Deterministic synthetic daily order history (starts on a Monday)."""
    rng = random.Random(SYNTHETIC_SEED)
    values = []
    for day in range(SYNTHETIC_WEEKS * 7):
        profile = SYNTHETIC_WEEK_PROFILE[day % 7]
        trend = 1.0 + 0.0008 * day
        noise = 1.0 + rng.uniform(-0.03, 0.03)
        values.append(100.0 * profile * trend * noise)
    return pd.Series(values, dtype=float)


@lru_cache(maxsize=1)
def weekly_seasonal_factors() -> Tuple[float, ...]:
    """Mon..Sun multiplicative factors (mean 1.0) extracted via STL decomposition."""
    history = _make_synthetic_history()
    decomposed = stl_decompose(history, period=7)
    level = float(decomposed["trend"].mean())
    raw = []
    for day in range(7):
        seasonal_day = float(decomposed["seasonal"].iloc[day::7].mean())
        raw.append(1.0 + seasonal_day / level)
    mean_raw = sum(raw) / len(raw)
    return tuple(r / mean_raw for r in raw)


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and period order curves for a project."""
    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_factor = float(
        getattr(project, "category_influence_factor", DEFAULT_CATEGORY_INFLUENCE_FACTOR)
    )
    if not 0.0 <= subsidy < 1.0:
        raise ValueError("platform subsidy rate must be in [0, 1)")
    if elasticity < 0:
        raise ValueError("price elasticity must be non-negative")
    if category_factor < 0:
        raise ValueError("category influence factor must be non-negative")

    # Tier 1: exposure
    loc = location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * loc

    # Tier 2: in-store conversion based on category match
    match = category_match_score(project.categories)
    in_store = min(1.0, BASE_IN_STORE_CONVERSION * match)

    # Tier 3: order conversion with price sensitivity to the platform subsidy
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    demand_multiplier = subsidy_demand_multiplier(subsidy, elasticity)
    order_conversion = min(1.0, float(project.conversion_rate) * demand_multiplier)

    average_daily_orders = exposure * in_store * order_conversion * category_factor

    factors = weekly_seasonal_factors()
    weekly_profile = {
        WEEKDAY_NAMES[i]: average_daily_orders * factors[i] for i in range(7)
    }
    weekday_factor = sum(factors[:5]) / 5.0
    weekend_factor = sum(factors[5:]) / 2.0
    period_curves = {
        "weekday": average_daily_orders * weekday_factor,
        "weekend": average_daily_orders * weekend_factor,
        "holiday": average_daily_orders * HOLIDAY_UPLIFT,
    }

    return {
        "predicted_daily_orders": average_daily_orders,
        "exposure": exposure,
        "location_factor": loc,
        "category_match": match,
        "in_store_conversion_rate": in_store,
        "base_conversion_rate": float(project.conversion_rate),
        "order_conversion_rate": order_conversion,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "demand_uplift_multiplier": demand_multiplier,
        "customer_unit_price": customer_unit_price,
        "category_influence_factor": category_factor,
        "weekly_order_profile": weekly_profile,
        "period_order_curves": period_curves,
    }
