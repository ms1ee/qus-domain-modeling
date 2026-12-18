"""Order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity under platform subsidy).
Weekday / weekend / holiday fluctuation is derived from an STL-style
decomposition (trend, seasonal, residual) of a synthetic multi-week pattern.
"""

from __future__ import annotations

from typing import Dict, List, Mapping

import pandas as pd

from ..core.project_models import Project

LOCATION_FACTORS: Dict[str, float] = {
    "commercial": 1.20,
    "office": 1.15,
    "transport hub": 1.30,
    "tourist": 1.25,
    "university": 1.10,
    "mixed": 1.05,
    "residential": 0.90,
}
DEFAULT_LOCATION_FACTOR = 1.00
CATEGORY_MATCH_FLOOR = 0.85
CATEGORY_MATCH_SPAN = 0.30
BASE_ORDER_CONVERSION_RATE = 0.60
WEEKDAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
WEEKDAY_PROFILE = (1.00, 0.95, 1.00, 1.05, 1.20, 1.35, 1.25)
HOLIDAY_MULTIPLIER = 1.40
STL_PERIOD = 7
STL_WEEKS = 8
HOLIDAY_DAY_INDEXES = (28, 29, 30)


def _clamp(value: float) -> float:
    return min(1.0, max(0.0, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier based on the business district type."""
    key = (business_circle_type or "").strip().lower()
    return LOCATION_FACTORS.get(key, DEFAULT_LOCATION_FACTOR)


def category_match_factor(categories: Mapping[str, float]) -> float:
    """Category match factor in [0.85, 1.15], rising with category diversity."""
    ratios = [max(0.0, float(v)) for v in categories.values()]
    total = sum(ratios)
    if total <= 0 or len(ratios) <= 1:
        return CATEGORY_MATCH_FLOOR
    shares = [r / total for r in ratios]
    n = len(shares)
    hhi = sum(s * s for s in shares)
    diversity = (1.0 - hhi) / (1.0 - 1.0 / n)
    diversity = min(1.0, max(0.0, diversity))
    return CATEGORY_MATCH_FLOOR + CATEGORY_MATCH_SPAN * diversity


def price_factor(subsidy_rate: float, price_elasticity: float) -> float:
    """Demand multiplier from a platform subsidy following a price elasticity model."""
    return 1.0 + price_elasticity * subsidy_rate


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def decompose_series(values: pd.Series, period: int = STL_PERIOD) -> pd.DataFrame:
    """Additive-style STL-like decomposition using a centered moving-average trend,
    a robust (median) seasonal index per phase and the remaining residual."""
    values = values.astype(float).reset_index(drop=True)
    trend = values.rolling(window=period, center=True, min_periods=1).mean()
    detrended = values / trend
    phase = pd.Series(range(len(values)), dtype=int) % period
    raw_seasonal = detrended.groupby(phase).median()
    raw_seasonal = raw_seasonal / raw_seasonal.mean()
    seasonal = phase.map(raw_seasonal).astype(float)
    residual = values / (trend * seasonal)
    return pd.DataFrame(
        {"observed": values, "trend": trend, "seasonal": seasonal, "residual": residual}
    )


def weekday_seasonal_index() -> List[float]:
    """Seasonal index for Mon..Sun derived from the STL-style decomposition (mean 1)."""
    values: List[float] = []
    for day in range(STL_WEEKS * 7):
        factor = WEEKDAY_PROFILE[day % 7]
        if day in HOLIDAY_DAY_INDEXES:
            factor *= HOLIDAY_MULTIPLIER
        values.append(factor)
    decomposition = decompose_series(pd.Series(values, dtype=float), STL_PERIOD)
    return [float(decomposition["seasonal"].iloc[d]) for d in range(7)]


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and time-period fluctuation curves."""
    location = location_factor(project.business_circle_type)
    exposure = project.daily_customers * location

    match = category_match_factor(project.categories)
    in_store_rate = _clamp(project.conversion_rate * match)

    demand_factor = price_factor(project.subsidy_rate, project.price_elasticity)
    order_rate = _clamp(BASE_ORDER_CONVERSION_RATE * demand_factor)

    influence = project.category_influence
    base_orders = exposure * in_store_rate * order_rate * influence

    unit_price = customer_unit_price(project.avg_item_price, project.subsidy_rate)

    seasonal = weekday_seasonal_index()
    weekly_curve = {WEEKDAY_NAMES[d]: base_orders * seasonal[d] for d in range(7)}
    weekday_avg = sum(seasonal[:5]) / 5.0
    weekend_avg = sum(seasonal[5:]) / 2.0
    period_orders = {
        "weekday": base_orders * weekday_avg,
        "weekend": base_orders * weekend_avg,
        "holiday": base_orders * HOLIDAY_MULTIPLIER,
    }

    return {
        "exposure": exposure,
        "location_factor": location,
        "in_store_conversion_rate": in_store_rate,
        "category_match": match,
        "order_conversion_rate": order_rate,
        "price_factor": demand_factor,
        "category_influence": influence,
        "customer_unit_price": unit_price,
        "predicted_daily_orders": base_orders,
        "weekly_curve": weekly_curve,
        "period_orders": period_orders,
        "seasonal_index": {WEEKDAY_NAMES[d]: seasonal[d] for d in range(7)},
    }
