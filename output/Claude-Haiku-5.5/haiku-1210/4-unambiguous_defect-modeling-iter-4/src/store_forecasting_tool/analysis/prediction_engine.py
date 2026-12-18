"""Three-stage order volume forecasting engine with STL-style seasonal decomposition.

Conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity with platform subsidy)
"""

import random
from typing import Any, Dict, List

import pandas as pd

from ..core.project_models import Project

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE_FACTOR = 1.0
BASE_IN_STORE_CONVERSION = 0.55
DEFAULT_CATEGORY_MATCH_WEIGHT = 0.6
HOLIDAY_UPLIFT = 1.15
HISTORY_WEEKS = 8
HISTORY_START = "2024-01-01"
HISTORY_NOISE = 0.03
HISTORY_TREND_PER_DAY = 0.002
RANDOM_SEED = 20240101

WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DOW_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.12, 1.30, 1.22)
HOUR_WEIGHTS = (
    0.2, 0.1, 0.05, 0.02, 0.02, 0.05, 0.4, 1.0,
    1.8, 1.2, 1.5, 3.2, 4.0, 2.5, 1.2, 0.8,
    0.9, 1.6, 3.5, 4.2, 3.0, 1.6, 0.8, 0.4,
)
PERIOD_TYPES = ("WEEKDAY", "WEEKEND", "HOLIDAY")

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport": 1.30,
    "station": 1.30,
    "commercial": 1.25,
    "business": 1.20,
    "tourist": 1.20,
    "office": 1.15,
    "university": 1.10,
    "campus": 1.10,
    "residential": 1.00,
    "community": 0.95,
    "industrial": 0.80,
}

CATEGORY_MATCH_WEIGHTS: Dict[str, float] = {
    "meal": 1.0, "rice": 1.0, "noodle": 1.0, "combo": 1.0, "main": 1.0,
    "snack": 0.8, "side": 0.8,
    "dessert": 0.75,
    "drink": 0.7, "beverage": 0.7, "coffee": 0.7, "tea": 0.7,
}


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier from the business district type."""
    text = str(business_circle_type or "").strip().lower()
    for keyword, factor in LOCATION_EXPOSURE_FACTORS.items():
        if keyword in text:
            return factor
    return 1.0


def _category_weight(name: str) -> float:
    text = name.lower()
    for keyword, weight in CATEGORY_MATCH_WEIGHTS.items():
        if keyword in text:
            return weight
    return DEFAULT_CATEGORY_MATCH_WEIGHT


def category_match_score(categories: Dict[str, float]) -> float:
    """Proportion-weighted category match score in [0, 1]."""
    total = sum(max(float(r), 0.0) for r in categories.values())
    if total <= 0:
        return DEFAULT_CATEGORY_MATCH_WEIGHT
    weighted = sum(max(float(r), 0.0) * _category_weight(n) for n, r in categories.items())
    return min(max(weighted / total, 0.0), 1.0)


def in_store_conversion_rate(match_score: float,
                             category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR) -> float:
    rate = BASE_IN_STORE_CONVERSION * (0.5 + 0.5 * match_score) * category_influence_factor
    return min(max(rate, 0.0), 1.0)


def order_conversion_rate(base_rate: float, subsidy_rate: float, price_elasticity: float) -> float:
    """Adjust the base order conversion for the subsidy-driven change in customer price.

    The customer price falls by subsidy_rate; demand changes by
    -elasticity * (relative price change).
    """
    price_change = -subsidy_rate
    demand_change = -price_elasticity * price_change
    return min(max(base_rate * (1.0 + demand_change), 0.0), 1.0)


def decompose_series(series: pd.Series, period: int = 7, iterations: int = 2) -> Dict[str, Any]:
    """STL-style multiplicative decomposition: iterated moving-average trend and
    day-of-week seasonal profile, with residuals."""
    values = series.astype(float)
    dow = pd.Series(values.index.dayofweek, index=values.index)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    profile = pd.Series(1.0, index=range(period))
    seasonal = pd.Series(1.0, index=values.index)
    for _ in range(iterations):
        ratio = values.div(trend.where(trend > 0, 1.0))
        grouped = ratio.groupby(dow).mean().reindex(range(period)).fillna(1.0)
        mean_value = grouped.mean()
        profile = grouped / mean_value if mean_value > 0 else grouped
        seasonal = dow.map(profile)
        deseasonal = values.div(seasonal.where(seasonal > 0, 1.0))
        trend = deseasonal.rolling(window=period, center=True, min_periods=1).mean()
    residual = values.div(trend.where(trend > 0, 1.0) * seasonal.where(seasonal > 0, 1.0))
    return {
        "trend": trend,
        "seasonal": seasonal,
        "residual": residual,
        "profile": {int(k): float(v) for k, v in profile.items()},
    }


def build_order_history(base_daily_orders: float, seed: int = RANDOM_SEED) -> pd.Series:
    """Synthetic daily order history (no POS history is supplied with a project)."""
    rng = random.Random(seed)
    index = pd.date_range(HISTORY_START, periods=HISTORY_WEEKS * 7, freq="D")
    values: List[float] = []
    for i, timestamp in enumerate(index):
        pattern = DOW_PATTERN[timestamp.dayofweek]
        trend = 1.0 + HISTORY_TREND_PER_DAY * i
        noise = 1.0 + rng.uniform(-HISTORY_NOISE, HISTORY_NOISE)
        values.append(base_daily_orders * pattern * trend * noise)
    return pd.Series(values, index=index, name="daily_orders")


def fluctuation_multipliers(profile: Dict[int, float]) -> Dict[str, float]:
    """Period multipliers (weekday, weekend, holiday) normalized to a weekly mean of 1."""
    weekday = sum(profile[i] for i in range(5)) / 5.0
    weekend = sum(profile[i] for i in (5, 6)) / 2.0
    norm = (5.0 * weekday + 2.0 * weekend) / 7.0
    if norm <= 0:
        return {"WEEKDAY": 1.0, "WEEKEND": 1.0, "HOLIDAY": HOLIDAY_UPLIFT}
    weekday_mult = weekday / norm
    weekend_mult = weekend / norm
    return {
        "WEEKDAY": weekday_mult,
        "WEEKEND": weekend_mult,
        "HOLIDAY": weekend_mult * HOLIDAY_UPLIFT,
    }


def hourly_curve(daily_orders: float, multiplier: float) -> List[float]:
    total = sum(HOUR_WEIGHTS)
    return [round(daily_orders * multiplier * w / total, 4) for w in HOUR_WEIGHTS]


def _validate_settings(subsidy_rate: float, price_elasticity: float,
                       category_influence_factor: float) -> None:
    if not 0.0 <= subsidy_rate < 1.0:
        raise ValueError("subsidy_rate must be in [0, 1)")
    if price_elasticity < 0:
        raise ValueError("price_elasticity must be non-negative")
    if category_influence_factor < 0:
        raise ValueError("category_influence_factor must be non-negative")


def predict_daily_orders(project: Project,
                         subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
                         price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
                         category_influence_factor: float = DEFAULT_CATEGORY_INFLUENCE_FACTOR
                         ) -> Dict[str, Any]:
    """Predict average daily orders and the fluctuation curves for a project."""
    _validate_settings(subsidy_rate, price_elasticity, category_influence_factor)

    location_factor = location_exposure_factor(project.business_circle_type)
    base_exposure = max(float(project.daily_customers), 0.0)
    exposure = base_exposure * location_factor

    match = category_match_score(project.categories)
    in_store = in_store_conversion_rate(match, category_influence_factor)

    base_conversion = min(max(float(project.conversion_rate), 0.0), 1.0)
    order_conv = order_conversion_rate(base_conversion, subsidy_rate, price_elasticity)

    daily = exposure * in_store * order_conv

    if daily > 0:
        history = build_order_history(daily)
        profile = decompose_series(history)["profile"]
    else:
        profile = {i: 1.0 for i in range(7)}
    multipliers = fluctuation_multipliers(profile)
    curves = {period: hourly_curve(daily, multipliers[period]) for period in PERIOD_TYPES}

    subsidized_price = float(project.avg_item_price) * (1.0 - subsidy_rate)

    stages = [
        {
            "stage_name": "exposure",
            "stage_order": 1,
            "conversion_rate": location_factor,
            "basis": f"location factor for '{project.business_circle_type}' on {base_exposure:.0f} daily passers-by",
            "output": exposure,
        },
        {
            "stage_name": "in_store_conversion",
            "stage_order": 2,
            "conversion_rate": in_store,
            "basis": f"category match {match:.2f} x influence factor {category_influence_factor:.2f}",
            "output": exposure * in_store,
        },
        {
            "stage_name": "order_conversion",
            "stage_order": 3,
            "conversion_rate": order_conv,
            "basis": f"price elasticity {price_elasticity:.2f} with {subsidy_rate:.1%} platform subsidy",
            "output": daily,
        },
    ]

    return {
        "predicted_daily_orders": daily,
        "exposure": exposure,
        "location_factor": location_factor,
        "category_match_score": match,
        "category_influence_factor": category_influence_factor,
        "in_store_conversion_rate": in_store,
        "base_order_conversion_rate": base_conversion,
        "order_conversion_rate": order_conv,
        "subsidy_rate": subsidy_rate,
        "price_elasticity": price_elasticity,
        "subsidized_unit_price": subsidized_price,
        "seasonal_profile": {WEEKDAY_NAMES[i]: round(profile[i], 4) for i in range(7)},
        "weekly_multipliers": {k: round(v, 4) for k, v in multipliers.items()},
        "fluctuation_curves": curves,
        "stages": stages,
    }
