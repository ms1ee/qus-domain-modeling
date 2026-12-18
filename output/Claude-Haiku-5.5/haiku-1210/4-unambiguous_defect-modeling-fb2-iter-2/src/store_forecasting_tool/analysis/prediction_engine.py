"""Order volume forecasting engine.

Three-tier conversion model:
  exposure (location factor) -> in-store conversion (category match)
  -> order conversion (price sensitivity under platform subsidy).
Fluctuation curves are produced by an STL-style decomposition
(trend via centered moving average, weekly seasonal profile, residual).
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_IN_STORE_CONVERSION_RATE = 0.35
FORECAST_METHOD = "Three-stage conversion funnel with STL-style weekly decomposition"

WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKLY_PATTERN = (0.92, 0.94, 0.96, 0.98, 1.12, 1.28, 1.20)
HOLIDAY_MULTIPLIER = 1.30
HOLIDAY_DAY_PATTERN = (1.00, 1.15, 0.90)
HISTORY_WEEKS = 8
SEASONAL_PERIOD = 7

LOCATION_KEYWORDS: tuple[tuple[str, float], ...] = (
    ("cbd", 1.15),
    ("core", 1.15),
    ("tourist", 1.10),
    ("scenic", 1.10),
    ("commercial", 1.10),
    ("office", 1.05),
    ("university", 0.95),
    ("school", 0.95),
    ("residential", 0.90),
    ("community", 0.90),
    ("suburb", 0.85),
    ("industrial", 0.80),
)


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    text = (business_circle_type or "").lower()
    for keyword, factor in LOCATION_KEYWORDS:
        if keyword in text:
            return factor
    return 1.0


def category_match_score(categories: dict[str, float]) -> float:
    """Category match score in [0.6, 1.0] based on the diversity of the product mix."""
    shares = [value for value in categories.values() if value > 0]
    total = sum(shares)
    if len(shares) < 2 or total <= 0:
        return 0.6
    probabilities = [share / total for share in shares]
    entropy = -sum(p * math.log(p) for p in probabilities)
    normalized = entropy / math.log(len(probabilities))
    return 0.6 + 0.4 * normalized


def decompose_stl_like(series: pd.Series, period: int = SEASONAL_PERIOD) -> pd.DataFrame:
    """STL-style additive decomposition: trend, seasonal and residual components."""
    if len(series) < 2 * period:
        raise ValueError("at least two full periods are required for decomposition")
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend
    positions = pd.Series(range(len(series)), index=series.index) % period
    seasonal_profile = detrended.groupby(positions).mean()
    seasonal_profile = seasonal_profile - seasonal_profile.mean()
    seasonal = positions.map(seasonal_profile)
    residual = series - trend - seasonal
    return pd.DataFrame(
        {"observed": series, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def build_synthetic_history(base_orders: float, weeks: int = HISTORY_WEEKS) -> pd.Series:
    """Build a weekly-patterned daily order history starting on a Monday."""
    index = pd.date_range("2024-01-01", periods=weeks * 7, freq="D")
    values = [base_orders * WEEKLY_PATTERN[day] for day in index.dayofweek]
    return pd.Series(values, index=index, name="orders", dtype=float)


def build_fluctuation_curves(base_orders: float) -> tuple[dict[str, Any], dict[str, Any]]:
    """Generate weekday, weekend and holiday fluctuation curves.

    Returns (curves, decomposition_summary).
    """
    history = build_synthetic_history(base_orders)
    decomposition = decompose_stl_like(history)
    profile = decomposition["seasonal"].groupby(history.index.dayofweek).mean()
    mean_level = float(history.mean())

    def factor(day: int) -> float:
        if mean_level <= 0:
            return 1.0
        return 1.0 + float(profile[day]) / mean_level

    weekday_days = range(0, 5)
    weekend_days = range(5, 7)
    curves = {
        "weekday": {
            "labels": [WEEKDAY_LABELS[d] for d in weekday_days],
            "values": [round(base_orders * factor(d), 2) for d in weekday_days],
        },
        "weekend": {
            "labels": [WEEKDAY_LABELS[d] for d in weekend_days],
            "values": [round(base_orders * factor(d), 2) for d in weekend_days],
        },
        "holiday": {
            "labels": [f"Holiday day {i + 1}" for i in range(len(HOLIDAY_DAY_PATTERN))],
            "values": [round(base_orders * HOLIDAY_MULTIPLIER * p, 2) for p in HOLIDAY_DAY_PATTERN],
        },
    }
    residual_std = float(decomposition["residual"].fillna(0.0).std())
    summary = {
        "method": "STL-style: centered moving-average trend + weekly seasonal profile + residual",
        "period_days": SEASONAL_PERIOD,
        "trend_mean": round(mean_level, 2),
        "seasonal_profile": {
            WEEKDAY_LABELS[d]: round(float(profile[d]), 2) for d in range(SEASONAL_PERIOD)
        },
        "residual_std": round(0.0 if math.isnan(residual_std) else residual_std, 4),
    }
    return curves, summary


def effective_order_uplift(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand uplift from a customer-facing price cut funded by platform subsidy.

    Price change = -subsidy_rate; demand change = -elasticity * price change.
    """
    return 1.0 + price_elasticity * subsidy_rate


def predict_with_parameters(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR,
) -> dict[str, Any]:
    """Forecast order volume with adjustable subsidy, elasticity and category influence."""
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence_factor <= 0:
        raise ValueError("category_influence_factor must be positive")

    loc = location_factor(project.business_circle_type)
    exposure = project.daily_customers * loc

    match = category_match_score(project.categories)
    in_store_rate = min(1.0, BASE_IN_STORE_CONVERSION_RATE * match * category_influence_factor)

    uplift = effective_order_uplift(subsidy_rate, price_elasticity)
    order_rate = min(1.0, project.conversion_rate * uplift)

    daily_orders = exposure * in_store_rate * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy_rate)
    curves, decomposition = build_fluctuation_curves(daily_orders)

    stages = [
        {
            "stage_name": "Exposure",
            "basis": f"Location factor for '{project.business_circle_type}'",
            "rate": round(loc, 4),
        },
        {
            "stage_name": "In-store conversion",
            "basis": f"Category match {match:.2f} x influence factor {category_influence_factor:.2f}",
            "rate": round(in_store_rate, 4),
        },
        {
            "stage_name": "Order conversion",
            "basis": (
                f"Base conversion x subsidy uplift ({subsidy_rate:.1%} subsidy, "
                f"elasticity {price_elasticity:.2f})"
            ),
            "rate": round(order_rate, 4),
        },
    ]

    return {
        "predicted_daily_orders": round(daily_orders, 2),
        "exposure_count": int(round(exposure)),
        "location_factor": round(loc, 4),
        "category_match_score": round(match, 4),
        "category_influence_factor": category_influence_factor,
        "in_store_conversion_rate": round(in_store_rate, 4),
        "order_conversion_rate": round(order_rate, 4),
        "subsidy_rate": subsidy_rate,
        "price_elasticity_coefficient": price_elasticity,
        "customer_unit_price": round(customer_unit_price, 2),
        "forecast_method": FORECAST_METHOD,
        "conversion_stages": stages,
        "fluctuation_curves": curves,
        "decomposition": decomposition,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast daily orders using default subsidy, elasticity and category factor."""
    return predict_with_parameters(project)
