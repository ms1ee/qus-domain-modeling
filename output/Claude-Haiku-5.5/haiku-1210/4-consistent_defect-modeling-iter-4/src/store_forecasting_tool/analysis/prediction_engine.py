"""Order volume forecasting engine.

Conversion chain:
    exposure rate (location factors)
      -> in-store conversion rate (category match x category influence)
      -> order conversion rate (price sensitivity to platform subsidy)
    predicted daily orders = passing customers x exposure x store conv. x order conv.

Daily volume curves for weekdays, weekends and holidays are produced with an
STL-style decomposition of the expected demand index over a four-week window.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from ..core.project_models import Project
from .stl import stl_decompose

DEFAULT_SUBSIDY_RATE = 0.05
DEFAULT_PRICE_ELASTICITY = 1.5
DEFAULT_CATEGORY_INFLUENCE = 1.0

FORECAST_DAYS = 28          # four weeks, day 0 is a Monday
PERIOD_LENGTH = 7
HOLIDAY_DAY_INDICES = frozenset({2, 3, 4})
HOLIDAY_FACTOR = 1.35
DAY_OF_WEEK_FACTORS = (0.90, 0.92, 0.94, 0.96, 1.05, 1.15, 1.12)  # Mon..Sun
TREND_GROWTH = 0.03

BUSINESS_CIRCLE_EXPOSURE: Dict[str, float] = {
    "cbd": 0.75,
    "office": 0.70,
    "mall": 0.80,
    "street": 0.65,
    "residential": 0.60,
    "university": 0.72,
    "transit": 0.78,
    "scenic": 0.68,
}
DEFAULT_EXPOSURE = 0.60
HIGH_TRAFFIC_THRESHOLD = 3000.0
HIGH_TRAFFIC_BONUS = 0.05

BASE_STORE_CONVERSION = 0.55
MAX_ORDER_CONVERSION = 0.95


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _exposure_rate(project: Project) -> float:
    key = project.business_circle_type.strip().lower()
    rate = BUSINESS_CIRCLE_EXPOSURE.get(key, DEFAULT_EXPOSURE)
    if project.daily_customers >= HIGH_TRAFFIC_THRESHOLD:
        rate += HIGH_TRAFFIC_BONUS
    return _clamp(rate, 0.05, 0.95)


def _category_match_score(project: Project) -> float:
    """Category match factor in [0.85, 1.15] based on menu diversity."""
    shares = [max(0.0, v) for v in project.categories.values()]
    total = sum(shares)
    if total <= 0 or len(shares) < 2:
        return 0.85
    normalized = [s / total for s in shares]
    hhi = sum(s * s for s in normalized)
    diversity = (1.0 - hhi) / (1.0 - 1.0 / len(normalized))
    return 0.85 + 0.30 * _clamp(diversity, 0.0, 1.0)


def _period_type(day_index: int) -> str:
    if day_index in HOLIDAY_DAY_INDICES:
        return "holiday"
    return "weekend" if day_index % PERIOD_LENGTH in (5, 6) else "weekday"


def _raw_demand_index(day_index: int) -> float:
    if _period_type(day_index) == "holiday":
        base = HOLIDAY_FACTOR
    else:
        base = DAY_OF_WEEK_FACTORS[day_index % PERIOD_LENGTH]
    trend = 1.0 + TREND_GROWTH * day_index / FORECAST_DAYS
    fluctuation = 1.0 + 0.02 * math.sin(day_index * 1.7)
    return base * trend * fluctuation


def _build_volume_curve(base_orders: float) -> List[Dict[str, Any]]:
    raw = [_raw_demand_index(d) for d in range(FORECAST_DAYS)]
    decomposition = stl_decompose(raw, period=PERIOD_LENGTH, seasonal_window=5)

    combined: List[float] = []
    for d in range(FORECAST_DAYS):
        value = decomposition["trend"][d] + decomposition["seasonal"][d]
        if _period_type(d) == "holiday":
            value += decomposition["remainder"][d]
        combined.append(max(0.0, value))

    mean_value = sum(combined) / len(combined)
    curve: List[Dict[str, Any]] = []
    for d, value in enumerate(combined):
        orders = value / mean_value * base_orders if mean_value > 0 else 0.0
        curve.append(
            {
                "day_index": d,
                "period_type": _period_type(d),
                "order_volume": round(orders, 2),
            }
        )
    return curve


def _period_averages(curve: List[Dict[str, Any]]) -> Dict[str, float]:
    buckets: Dict[str, List[float]] = {"weekday": [], "weekend": [], "holiday": []}
    for item in curve:
        buckets[item["period_type"]].append(item["order_volume"])
    return {k: (sum(v) / len(v) if v else 0.0) for k, v in buckets.items()}


def run_forecast(
    project: Project,
    subsidy_rate: float = DEFAULT_SUBSIDY_RATE,
    price_elasticity: float = DEFAULT_PRICE_ELASTICITY,
    category_influence: float = DEFAULT_CATEGORY_INFLUENCE,
) -> Dict[str, Any]:
    """Run the forecast with explicit scenario parameters."""
    if not 0.0 <= subsidy_rate <= 0.5:
        raise ValueError("subsidy_rate must be between 0 and 0.5")
    if price_elasticity <= 0:
        raise ValueError("price_elasticity must be positive")
    if category_influence <= 0:
        raise ValueError("category_influence must be positive")

    exposure = _exposure_rate(project)
    store_conversion = _clamp(
        BASE_STORE_CONVERSION * _category_match_score(project) * category_influence,
        0.01,
        0.95,
    )
    effective_price = project.avg_item_price * (1.0 - subsidy_rate)
    price_lift = 1.0 + price_elasticity * subsidy_rate
    order_conversion = _clamp(project.conversion_rate * price_lift, 0.0, MAX_ORDER_CONVERSION)

    daily_orders = max(0.0, project.daily_customers) * exposure * store_conversion * order_conversion
    curve = _build_volume_curve(daily_orders)

    return {
        "predicted_daily_orders": daily_orders,
        "exposure_rate": exposure,
        "store_conversion_rate": store_conversion,
        "order_conversion_rate": order_conversion,
        "avg_item_price": project.avg_item_price,
        "effective_price": effective_price,
        "volume_curve": curve,
        "period_averages": _period_averages(curve),
        "forecast_settings": {
            "subsidy_rate": subsidy_rate,
            "price_elasticity": price_elasticity,
            "category_influence": category_influence,
        },
    }


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Forecast daily orders and volume curves with default scenario settings."""
    return run_forecast(project)
