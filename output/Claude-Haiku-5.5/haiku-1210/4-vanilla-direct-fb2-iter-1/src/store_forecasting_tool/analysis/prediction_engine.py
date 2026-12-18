"""Three-tier order volume forecasting with STL-based fluctuation curves."""

from __future__ import annotations

import random
from typing import Any, Dict, List, Tuple

from ..core.project_models import SIMULATION_DEFAULTS
from .stl import stl_decompose

DEFAULT_SUBSIDY_RATE = SIMULATION_DEFAULTS["subsidy_rate"]
DEFAULT_PRICE_ELASTICITY = SIMULATION_DEFAULTS["price_elasticity"]
DEFAULT_CATEGORY_INFLUENCE = SIMULATION_DEFAULTS["category_influence"]

BASE_ORDER_CONVERSION = 0.60
BENCHMARK_PRICE = 35.0
HISTORY_WEEKS = 12
STL_PERIOD = 7
RANDOM_SEED = 20240101
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_SHAPE = [0.95, 0.93, 0.97, 1.00, 1.08, 1.00, 1.00]

# kind: (location factor, weekend multiplier, holiday uplift, keywords)
CIRCLE_PROFILES: Dict[str, Tuple[float, float, float, Tuple[str, ...]]] = {
    "commercial": (1.25, 1.15, 1.25, ("commercial", "business", "downtown", "mall", "商业", "商圈", "市中心", "购物")),
    "office": (1.15, 0.80, 0.85, ("office", "写字楼", "办公")),
    "university": (1.10, 0.95, 1.10, ("university", "campus", "college", "school", "高校", "大学", "学校")),
    "tourist": (1.20, 1.30, 1.40, ("tourist", "scenic", "景区", "旅游")),
    "transport": (1.20, 1.05, 1.15, ("transport", "station", "hub", "airport", "交通", "车站", "机场", "地铁")),
    "residential": (1.00, 1.10, 1.20, ("residential", "community", "社区", "住宅", "居民")),
}
DEFAULT_PROFILE = (1.0, 1.0, 1.2)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


def classify_business_circle(text: Any) -> str:
    """Map a free-text business circle type to a profile kind."""
    lowered = str(text or "").lower()
    for kind, (_, _, _, keywords) in CIRCLE_PROFILES.items():
        if any(keyword in lowered for keyword in keywords):
            return kind
    return "default"


def _profile_for(kind: str) -> Tuple[float, float, float]:
    if kind in CIRCLE_PROFILES:
        location, weekend, holiday, _ = CIRCLE_PROFILES[kind]
        return location, weekend, holiday
    return DEFAULT_PROFILE


def _category_match(categories: Dict[str, float]) -> float:
    """Category match score from category diversity (balanced mix scores higher)."""
    total = sum(max(0.0, float(v)) for v in (categories or {}).values())
    if total <= 0:
        return 0.8
    shares = [max(0.0, float(v)) / total for v in categories.values()]
    diversity = 1.0 - sum(s * s for s in shares)
    return _clamp(0.8 + 0.5 * diversity, 0.8, 1.15)


def _build_history(weekend_multiplier: float) -> List[float]:
    """Synthetic daily order history shaped by the weekly pattern and deterministic noise."""
    rng = random.Random(RANDOM_SEED)
    series: List[float] = []
    for _ in range(HISTORY_WEEKS):
        for day in range(7):
            shape = WEEKDAY_SHAPE[day] * (weekend_multiplier if day >= 5 else 1.0)
            noise = rng.gauss(0.0, 0.04)
            series.append(100.0 * shape * (1.0 + noise))
    return series


def _weekly_profile(weekend_multiplier: float) -> List[float]:
    """Derive a normalized (mean 1) day-of-week profile via STL decomposition."""
    series = _build_history(weekend_multiplier)
    _, seasonal, _ = stl_decompose(series, STL_PERIOD)
    level = sum(series) / len(series)
    by_day = [0.0] * 7
    for index, value in enumerate(seasonal):
        by_day[index % 7] += value
    averages = [total / HISTORY_WEEKS for total in by_day]
    profile = [1.0 + avg / level for avg in averages]
    mean = sum(profile) / len(profile)
    return [p / mean for p in profile]


def predict_daily_orders(project) -> dict:
    """Predict average daily orders through exposure -> in-store -> order conversion."""
    subsidy = _clamp(getattr(project, "subsidy_rate", DEFAULT_SUBSIDY_RATE), 0.0, 0.5)
    elasticity = max(0.0, float(getattr(project, "price_elasticity", DEFAULT_PRICE_ELASTICITY)))
    category_influence = max(
        0.0, float(getattr(project, "category_influence", DEFAULT_CATEGORY_INFLUENCE))
    )

    kind = classify_business_circle(project.business_circle_type)
    location_factor, weekend_multiplier, holiday_uplift = _profile_for(kind)

    # Tier 1: exposure prediction from location factors
    exposure = max(0.0, float(project.daily_customers)) * location_factor

    # Tier 2: in-store conversion from category match
    category_match = _category_match(project.categories)
    in_store_rate = _clamp(
        float(project.conversion_rate) * category_match * category_influence, 0.0, 1.0
    )

    # Tier 3: order conversion from price sensitivity and platform subsidy
    effective_price = max(0.01, float(project.avg_item_price) * (1.0 - subsidy))
    demand_uplift = 1.0 + elasticity * subsidy
    price_sensitivity = _clamp(BENCHMARK_PRICE / effective_price, 0.8, 1.2)
    order_rate = _clamp(BASE_ORDER_CONVERSION * demand_uplift * price_sensitivity, 0.0, 1.0)

    orders = exposure * in_store_rate * order_rate

    profile = _weekly_profile(weekend_multiplier)
    weekly_orders = [round(orders * p, 2) for p in profile]
    weekday_avg = sum(profile[:5]) / 5.0
    weekend_avg = sum(profile[5:]) / 2.0

    return {
        "business_circle_kind": kind,
        "location_factor": location_factor,
        "exposure": exposure,
        "category_match": category_match,
        "category_influence": category_influence,
        "in_store_conversion_rate": in_store_rate,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "customer_unit_price_before_subsidy": float(project.avg_item_price),
        "effective_unit_price": effective_price,
        "demand_uplift": demand_uplift,
        "price_sensitivity": price_sensitivity,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": orders,
        "fluctuation": {
            "weekday_orders": orders * weekday_avg,
            "weekend_orders": orders * weekend_avg,
            "holiday_orders": orders * holiday_uplift,
            "holiday_uplift": holiday_uplift,
            "weekly_profile": profile,
            "weekly_orders": weekly_orders,
            "day_names": list(DAY_NAMES),
        },
    }
