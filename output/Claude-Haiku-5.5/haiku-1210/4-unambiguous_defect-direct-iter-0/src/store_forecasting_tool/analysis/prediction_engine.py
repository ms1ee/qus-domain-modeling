"""Three-tier order volume forecasting engine.

Chain: exposure (location factor) -> in-store conversion (category match)
-> order conversion (price sensitivity with platform subsidy). A synthetic
8-week daily history is decomposed with STL to derive weekday / weekend /
holiday fluctuation curves.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

from ..core.project_models import Project
from .time_series import stl_decompose

BASE_ORDER_CONVERSION = 0.85
HISTORY_WEEKS = 8
HOLIDAY_INDEXES = (10, 11)  # zero-based days of the history treated as a holiday
HOLIDAY_UPLIFT = 1.15
WEEKLY_SEASONALITY = (0.88, 0.90, 0.92, 0.95, 1.08, 1.22, 1.15)  # Mon..Sun
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

LOCATION_FACTORS: Dict[str, float] = {
    "transport hub": 1.25,
    "business district": 1.20,
    "cbd": 1.20,
    "office": 1.15,
    "mall": 1.15,
    "university": 1.10,
    "residential": 1.00,
    "community": 0.95,
    "tourist": 0.95,
    "scenic": 0.90,
}


def location_factor(project: Project) -> float:
    """Exposure multiplier derived from the business district type."""
    circle = str(project.business_circle_type).strip().lower()
    for keyword, factor in LOCATION_FACTORS.items():
        if keyword in circle:
            return factor
    return 1.0


def category_match(project: Project) -> float:
    """Category match score: diversity of the category mix times the influence factor."""
    shares = [v for v in project.normalized_categories().values() if v > 0]
    count = len(shares)
    if count <= 1:
        balance = 0.0
    else:
        entropy = -sum(p * math.log(p) for p in shares)
        balance = entropy / math.log(count)
    base = 0.85 + 0.15 * balance
    return max(0.0, min(1.5, base * float(project.category_influence_factor)))


def _estimate_weekly_profile() -> Tuple[List[float], Dict[str, float]]:
    """Build a synthetic history, decompose it with STL and derive day-type factors."""
    n = HISTORY_WEEKS * 7
    history: List[float] = []
    for day in range(n):
        growth = 1.0 + 0.002 * day
        weekly = WEEKLY_SEASONALITY[day % 7]
        holiday = HOLIDAY_UPLIFT if day in HOLIDAY_INDEXES else 1.0
        noise = 1.0 + 0.02 * math.sin(day * 0.9)
        history.append(100.0 * growth * weekly * holiday * noise)

    parts = stl_decompose(history, period=7)
    fitted = [t + s for t, s in zip(parts["trend"], parts["seasonal"])]

    raw_profile = []
    for k in range(7):
        values = fitted[k::7]
        raw_profile.append(sum(values) / len(values))
    mean_profile = sum(raw_profile) / 7.0
    profile = [p / mean_profile for p in raw_profile]

    weekday = sum(profile[:5]) / 5.0
    weekend = sum(profile[5:]) / 2.0
    ratios = [history[d] / fitted[d] for d in HOLIDAY_INDEXES if fitted[d] > 0]
    uplift = min(1.5, max(1.0, sum(ratios) / len(ratios))) if ratios else HOLIDAY_UPLIFT
    holiday = weekend * uplift
    return profile, {"weekday": weekday, "weekend": weekend, "holiday": holiday}


def predict_daily_orders(project: Project) -> Dict:
    """Predict average daily orders and fluctuation curves for a project.

    Returns a dict with keys including "predicted_daily_orders" (float),
    "effective_unit_price" (float, customer price after platform subsidy),
    "fluctuation_curve" (weekday/weekend/holiday daily orders),
    "weekly_curve" (7 daily values Mon..Sun) and intermediate tier values.
    """
    loc = location_factor(project)
    exposure = max(0.0, float(project.daily_customers)) * loc

    match = category_match(project)
    in_store = max(0.0, min(1.0, float(project.conversion_rate) * match))

    subsidy = max(0.0, float(project.platform_subsidy_rate))
    elasticity = max(0.0, float(project.price_elasticity))
    base_price = float(project.avg_item_price)
    effective_price = base_price * (1.0 - subsidy)
    price_change = -subsidy  # relative change of the customer unit price
    demand_uplift = 1.0 + elasticity * (-price_change)
    order_conv = max(0.0, min(1.0, BASE_ORDER_CONVERSION * demand_uplift))

    predicted = exposure * in_store * order_conv

    profile, factors = _estimate_weekly_profile()
    fluctuation = {name: predicted * factor for name, factor in factors.items()}
    weekly_curve = [predicted * p for p in profile]

    return {
        "location_factor": loc,
        "exposure": exposure,
        "category_match": match,
        "category_influence_factor": float(project.category_influence_factor),
        "in_store_conversion": in_store,
        "subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "base_unit_price": base_price,
        "effective_unit_price": effective_price,
        "price_change": price_change,
        "demand_uplift": demand_uplift,
        "order_conversion": order_conv,
        "predicted_daily_orders": predicted,
        "day_type_factors": factors,
        "fluctuation_curve": fluctuation,
        "weekly_curve": weekly_curve,
        "weekly_curve_labels": list(WEEKDAY_LABELS),
    }
