"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure prediction (location factor)
      -> in-store conversion rate (category match)
      -> order conversion rate (price sensitivity under platform subsidy)
The resulting average daily orders are expanded into weekday / weekend / holiday
volume curves through an STL-style decomposition.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping

from .stl_decomposition import seasonal_profile, stl_decompose

LOCATION_EXPOSURE_FACTORS: Dict[str, float] = {
    "transport_hub": 1.25,
    "commercial_core": 1.20,
    "university": 1.10,
    "office": 1.05,
    "tourist": 1.00,
    "community": 0.95,
    "residential": 0.90,
    "suburban": 0.80,
}
DEFAULT_LOCATION_FACTOR = 1.0

ORDER_CONVERSION_BASE = 0.80
MAX_ORDER_CONVERSION = 0.95
CATEGORY_MATCH_BOUNDS = (0.5, 1.5)

HISTORY_DAYS = 56
WEEKDAY_PATTERN = (0.92, 0.90, 0.95, 0.98, 1.10, 1.25, 1.20)  # Mon..Sun assumed weekly shape
HOLIDAY_INDICES = (45, 46, 47)  # three-day holiday inside the modelled history window
HOLIDAY_UPLIFT = 1.35
WEEKDAY_LABELS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
DECOMPOSITION_METHOD = "STL-style trend+seasonal decomposition (period=7)"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def normalize_circle_type(text: str) -> str:
    return str(text).strip().lower().replace(" ", "_").replace("-", "_")


def location_exposure_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    return LOCATION_EXPOSURE_FACTORS.get(
        normalize_circle_type(business_circle_type), DEFAULT_LOCATION_FACTOR
    )


def category_match_factor(categories: Mapping[str, float], influence: Mapping[str, float]) -> float:
    """Proportion-weighted category influence, bounded to a reasonable range."""
    total = sum(categories.values())
    if total <= 0:
        return 1.0
    weighted = sum(ratio * influence.get(name, 1.0) for name, ratio in categories.items()) / total
    return _clamp(weighted, *CATEGORY_MATCH_BOUNDS)


def price_order_multiplier(subsidy_rate: float, elasticity: float) -> float:
    """Demand multiplier from a platform subsidy using a constant price elasticity.

    The subsidy lowers the customer unit price by ``subsidy_rate``; demand changes by
    ``elasticity * price change``, so the multiplier is ``1 + elasticity * subsidy_rate``.
    """
    price_change = -subsidy_rate
    return max(0.0, 1.0 - elasticity * price_change)


def customer_unit_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer-facing unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def _assumed_history(base_daily_orders: float) -> List[float]:
    history = []
    for day in range(HISTORY_DAYS):
        value = base_daily_orders * WEEKDAY_PATTERN[day % 7]
        if day in HOLIDAY_INDICES:
            value *= HOLIDAY_UPLIFT
        history.append(value)
    return history


def build_volume_curves(base_daily_orders: float) -> List[Dict[str, Any]]:
    """Generate weekday, weekend and holiday order volume curves."""
    if base_daily_orders <= 0:
        return [
            {"periodType": "weekday", "decompositionMethod": DECOMPOSITION_METHOD,
             "values": [0.0] * 5, "labels": list(WEEKDAY_LABELS[:5])},
            {"periodType": "weekend", "decompositionMethod": DECOMPOSITION_METHOD,
             "values": [0.0] * 2, "labels": list(WEEKDAY_LABELS[5:])},
            {"periodType": "holiday", "decompositionMethod": DECOMPOSITION_METHOD,
             "values": [0.0] * len(HOLIDAY_INDICES),
             "labels": [f"Holiday day {i + 1}" for i in range(len(HOLIDAY_INDICES))]},
        ]

    history = _assumed_history(base_daily_orders)
    decomposition = stl_decompose(history, period=7)
    trend = decomposition["trend"]
    profile = seasonal_profile(history, trend, period=7)

    holiday_ratios = []
    for index in HOLIDAY_INDICES:
        level = trend[index] if trend[index] > 0 else base_daily_orders
        ratio = history[index] / level
        holiday_ratios.append(ratio / profile[index % 7])
    holiday_multiplier = sum(holiday_ratios) / len(holiday_ratios)

    weekday_values = [round(base_daily_orders * profile[d], 2) for d in range(5)]
    weekend_values = [round(base_daily_orders * profile[d], 2) for d in (5, 6)]
    holiday_values = [
        round(base_daily_orders * profile[i % 7] * holiday_multiplier, 2) for i in HOLIDAY_INDICES
    ]
    return [
        {"periodType": "weekday", "decompositionMethod": DECOMPOSITION_METHOD,
         "values": weekday_values, "labels": list(WEEKDAY_LABELS[:5])},
        {"periodType": "weekend", "decompositionMethod": DECOMPOSITION_METHOD,
         "values": weekend_values, "labels": list(WEEKDAY_LABELS[5:])},
        {"periodType": "holiday", "decompositionMethod": DECOMPOSITION_METHOD,
         "values": holiday_values,
         "labels": [f"Holiday day {i + 1}" for i in range(len(HOLIDAY_INDICES))]},
    ]


def predict_daily_orders(project: Any) -> Dict[str, Any]:
    """Forecast average daily orders and related conversion details for a project."""
    location_factor = location_exposure_factor(project.business_circle_type)
    exposed_customers = project.daily_customers * location_factor

    category_factor = category_match_factor(project.categories, project.category_influence)
    in_store_rate = _clamp(project.conversion_rate * category_factor, 0.0, 1.0)

    price_multiplier = price_order_multiplier(project.subsidy_rate, project.price_elasticity)
    order_rate = _clamp(ORDER_CONVERSION_BASE * price_multiplier, 0.0, MAX_ORDER_CONVERSION)

    daily_orders = exposed_customers * in_store_rate * order_rate
    unit_price = customer_unit_price(project.avg_item_price, project.subsidy_rate)

    stages = [
        {
            "stageName": "exposure",
            "conversionRate": location_factor,
            "basis": f"location factor for district type '{project.business_circle_type}'",
        },
        {
            "stageName": "in_store_conversion",
            "conversionRate": in_store_rate,
            "basis": f"category match factor {category_factor:.3f}",
        },
        {
            "stageName": "order_conversion",
            "conversionRate": order_rate,
            "basis": (
                f"price elasticity {project.price_elasticity:.2f} with "
                f"subsidy rate {project.subsidy_rate:.1%}"
            ),
        },
    ]

    return {
        "predicted_daily_orders": daily_orders,
        "exposed_customers": exposed_customers,
        "location_exposure_factor": location_factor,
        "in_store_conversion_rate": in_store_rate,
        "category_match_factor": category_factor,
        "order_conversion_rate": order_rate,
        "price_order_multiplier": price_multiplier,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "customer_unit_price": unit_price,
        "forecast_method": "three-stage conversion chain with STL-style volume decomposition",
        "conversion_stages": stages,
        "volume_curves": build_volume_curves(daily_orders),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }
