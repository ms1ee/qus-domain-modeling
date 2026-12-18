"""Order volume forecasting engine.

Conversion chain: exposure (location factor) -> in-store conversion
(category match) -> order conversion (price sensitivity to platform subsidy).
A STL-style decomposition produces volume fluctuation curves for weekdays,
weekends and holidays.
"""

from __future__ import annotations

import math
import random
from typing import Dict, Tuple

import pandas as pd

from ..core.project_models import (
    DEFAULT_CATEGORY_INFLUENCE_FACTOR,
    DEFAULT_PLATFORM_SUBSIDY_RATE,
    DEFAULT_PRICE_ELASTICITY,
)

BASE_IN_STORE_CONVERSION = 0.55
DEFAULT_LOCATION_FACTOR = 1.0
LOCATION_EXPOSURE_FACTORS = {
    "transport hub": 1.30,
    "business district": 1.20,
    "office": 1.20,
    "tourist": 1.25,
    "commercial": 1.15,
    "campus": 1.10,
    "residential": 1.00,
    "community": 0.95,
}
# Repeating daily multipliers for each period type (one cycle = one pattern).
PERIOD_PATTERNS = {
    "weekday": [0.92, 0.96, 1.00, 1.04, 1.12],
    "weekend": [1.18, 1.26],
    "holiday": [1.30, 1.45, 1.20],
}
PERIOD_CYCLES = 8
NOISE_STD = 0.03
RANDOM_SEED = 2024


def get_location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = (business_circle_type or "").strip().lower()
    for name, factor in LOCATION_EXPOSURE_FACTORS.items():
        if name in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def calculate_category_match(categories: Dict[str, float]) -> float:
    """Normalized entropy of the category mix (0 = single category, 1 = evenly balanced)."""
    values = [v for v in categories.values() if v > 0]
    total = sum(values)
    if len(values) <= 1 or total <= 0:
        return 0.0
    probs = [v / total for v in values]
    entropy = -sum(p * math.log(p) for p in probs)
    return entropy / math.log(len(probs))


def _simulate_period_series(period_type: str, rng: random.Random) -> pd.Series:
    pattern = PERIOD_PATTERNS[period_type]
    values = []
    for _ in range(PERIOD_CYCLES):
        for multiplier in pattern:
            values.append(multiplier * (1.0 + rng.gauss(0.0, NOISE_STD)))
    return pd.Series(values, dtype=float)


def decompose_stl_like(series: pd.Series, period: int) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """Additive STL-style decomposition: trend (centered moving average),
    seasonal (mean detrended value per cycle position), and residual."""
    trend = series.rolling(window=period, center=True, min_periods=1).mean()
    detrended = series - trend
    positions = pd.Series([i % period for i in range(len(series))], index=series.index)
    profile = detrended.groupby(positions).mean()
    seasonal = positions.map(profile).astype(float)
    seasonal = seasonal - seasonal.mean()
    residual = series - trend - seasonal
    return trend, seasonal, residual


def build_volume_fluctuation_curves(predicted_daily_orders: float) -> Dict[str, dict]:
    """Decompose simulated weekday/weekend/holiday series and scale to the forecast."""
    rng = random.Random(RANDOM_SEED)
    stats = {}
    for period_type, pattern in PERIOD_PATTERNS.items():
        series = _simulate_period_series(period_type, rng)
        trend, seasonal, residual = decompose_stl_like(series, len(pattern))
        stats[period_type] = {
            "level": float(series.mean()),
            "trend": float(trend.mean()),
            "seasonal": float((seasonal.max() - seasonal.min()) / 2.0),
            "residual": float(residual.std(ddof=0)),
        }

    base_level = stats["weekday"]["level"]
    curves = {}
    for period_type, s in stats.items():
        level_index = s["level"] / base_level
        curves[period_type] = {
            "period_type": period_type,
            "level_index": level_index,
            "predicted_daily_orders": predicted_daily_orders * level_index,
            "trend_component": s["trend"] / base_level,
            "seasonal_component": s["seasonal"] / base_level,
            "residual_component": s["residual"] / base_level,
        }
    return curves


def predict_daily_orders(project) -> dict:
    """Forecast average daily orders and related conversion metrics."""
    subsidy = float(getattr(project, "platform_subsidy_rate", DEFAULT_PLATFORM_SUBSIDY_RATE))
    elasticity = float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY))
    category_factor = float(getattr(project, "category_influence_factor",
                                    DEFAULT_CATEGORY_INFLUENCE_FACTOR))

    # Stage 1: exposure from location factors.
    location_factor = get_location_factor(project.business_circle_type)
    exposure = float(project.daily_customers) * location_factor

    # Stage 2: in-store conversion from category match.
    category_match = calculate_category_match(project.categories)
    in_store_rate = BASE_IN_STORE_CONVERSION * (0.8 + 0.4 * category_match)

    # Stage 3: order conversion from price sensitivity to subsidy.
    customer_unit_price = float(project.avg_item_price) * (1.0 - subsidy)
    price_uplift = 1.0 + elasticity * subsidy
    order_rate = min(1.0, float(project.conversion_rate) * price_uplift)

    predicted = exposure * in_store_rate * order_rate * category_factor
    curves = build_volume_fluctuation_curves(predicted)

    stages = [
        {"stage_name": "Exposure", "conversion_rate": location_factor,
         "basis": f"location factor for '{project.business_circle_type}'"},
        {"stage_name": "In-store conversion", "conversion_rate": in_store_rate,
         "basis": f"category match {category_match:.3f}"},
        {"stage_name": "Order conversion", "conversion_rate": order_rate,
         "basis": f"price sensitivity: subsidy {subsidy:.1%}, elasticity {elasticity:.2f}"},
    ]

    return {
        "location_factor": location_factor,
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted,
        "customer_unit_price": customer_unit_price,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "category_influence_factor": category_factor,
        "conversion_stages": stages,
        "volume_fluctuation": curves,
    }
