"""Order volume forecasting: exposure -> in-store conversion -> order conversion.

Also produces weekday / weekend / holiday fluctuation curves via STL decomposition.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Tuple

from ..core.project_models import Project
from .time_series import stl_decompose

BASE_ORDER_RATE = 0.55                 # baseline share of in-store visitors who place an order
CATEGORY_BASE_MATCH = 0.8              # category match when diversity is zero
CATEGORY_DIVERSITY_WEIGHT = 0.4        # extra match contributed by a diverse menu
DEFAULT_CIRCLE_FACTOR = 1.0
TIER_ONE_CITY_BONUS = 1.10
TIER_ONE_CITIES = {"beijing", "shanghai", "guangzhou", "shenzhen"}
CIRCLE_FACTORS: Tuple[Tuple[str, float], ...] = (
    ("tourist", 1.30),
    ("commercial", 1.25),
    ("business", 1.25),
    ("office", 1.20),
    ("university", 1.15),
    ("school", 1.15),
    ("community", 1.05),
    ("residential", 1.00),
)

SERIES_DAYS = 28
SEASON_PERIOD = 7
REFERENCE_START = date(2025, 1, 27)    # a Monday; the reference window for fluctuation curves
HOLIDAY_DATES = {date(2025, 1, 28), date(2025, 1, 29), date(2025, 1, 30), date(2025, 1, 31)}
HOLIDAY_FACTOR = 1.5
WEEKDAY_PATTERN = [0.92, 0.90, 0.94, 0.96, 1.10, 1.28, 1.18]  # Monday..Sunday
WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WEEKLY_GROWTH = 0.002


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(project: Project) -> float:
    """Exposure multiplier derived from business district type and city tier."""
    circle = (project.business_circle_type or "").strip().lower()
    factor = DEFAULT_CIRCLE_FACTOR
    for keyword, value in CIRCLE_FACTORS:
        if keyword in circle:
            factor = value
            break
    if (project.city or "").strip().lower() in TIER_ONE_CITIES:
        factor *= TIER_ONE_CITY_BONUS
    return factor


def category_match_factor(categories: Dict[str, float], influence: float) -> float:
    """Category match based on menu diversity (normalised entropy) and the influence factor."""
    values = [float(v) for v in (categories or {}).values() if float(v) > 0]
    if len(values) <= 1:
        diversity = 0.0
    else:
        total = sum(values)
        probs = [v / total for v in values]
        entropy = -sum(p * math.log(p) for p in probs)
        diversity = entropy / math.log(len(values))
    match = CATEGORY_BASE_MATCH + CATEGORY_DIVERSITY_WEIGHT * diversity
    return match * max(float(influence), 0.0)


def _fluctuation_profile(base: float) -> Dict[str, Any]:
    """Build a 28-day order curve and decompose it with STL (period = 7)."""
    if base <= 0:
        return {
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "weekly_seasonal_index": {name: 1.0 for name in WEEKDAY_NAMES},
            "fluctuation_curve": [],
        }

    days: List[date] = []
    raw: List[float] = []
    kinds: List[str] = []
    weekdays: List[int] = []
    for i in range(SERIES_DAYS):
        day = REFERENCE_START + timedelta(days=i)
        wd = day.weekday()
        multiplier = WEEKDAY_PATTERN[wd] * (1 + WEEKLY_GROWTH * i / SEASON_PERIOD)
        if day in HOLIDAY_DATES:
            multiplier *= HOLIDAY_FACTOR
            kind = "holiday"
        elif wd >= 5:
            kind = "weekend"
        else:
            kind = "weekday"
        days.append(day)
        raw.append(multiplier)
        kinds.append(kind)
        weekdays.append(wd)

    mean_raw = sum(raw) / len(raw)
    series = [base * m / mean_raw for m in raw]
    decomposition = stl_decompose(series, SEASON_PERIOD)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]
    seasonal = decomposition["seasonal"]
    n = len(series)

    def _avg(kind: str) -> float:
        vals = [fitted[i] for i in range(n) if kinds[i] == kind]
        return sum(vals) / len(vals) if vals else base

    weekly_index: Dict[str, float] = {}
    for wd in range(7):
        vals = [seasonal[i] for i in range(n) if weekdays[i] == wd]
        mean_seasonal = sum(vals) / len(vals) if vals else 0.0
        weekly_index[WEEKDAY_NAMES[wd]] = 1 + mean_seasonal / base

    curve = [
        {"date": days[i].isoformat(), "type": kinds[i], "orders": fitted[i]}
        for i in range(n)
    ]
    return {
        "weekday_orders": _avg("weekday"),
        "weekend_orders": _avg("weekend"),
        "holiday_orders": _avg("holiday"),
        "weekly_seasonal_index": weekly_index,
        "fluctuation_curve": curve,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders with the three-tier conversion chain.

    Chain:
      1. exposure = daily customers x location factor
      2. in-store conversion = conversion rate x category match x influence factor
      3. order conversion = base order rate x (1 + elasticity x subsidy rate)
    Customer unit price after subsidy = average item price x (1 - subsidy rate).
    """
    location = location_factor(project)
    exposure = max(float(project.daily_customers), 0.0) * location

    category_match = category_match_factor(project.categories, project.category_influence_factor)
    in_store_rate = _clamp(float(project.conversion_rate) * category_match, 0.0, 1.0)

    subsidy = max(float(project.platform_subsidy_rate), 0.0)
    elasticity = max(float(project.price_elasticity), 0.0)
    order_rate = _clamp(BASE_ORDER_RATE * (1 + elasticity * subsidy), 0.0, 1.0)

    effective_price = float(project.avg_item_price) * (1 - subsidy)
    predicted = exposure * in_store_rate * order_rate

    result: Dict[str, Any] = {
        "location_factor": location,
        "exposure": exposure,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "order_conversion_rate": order_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "effective_price": effective_price,
        "predicted_daily_orders": predicted,
    }
    result.update(_fluctuation_profile(predicted))
    return result
