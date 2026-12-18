"""Order volume forecasting engine.

Two-tier conversion chain:
    exposure prediction (location factor)
      -> in-store conversion (conversion rate x category match)
      -> order conversion (price sensitivity under platform subsidy)
Time-period fluctuation curves (weekday / weekend / holiday) come from an STL decomposition.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..core.project_models import Project
from ..core.settings import (
    BASE_ORDER_CONVERSION_RATE,
    CATEGORY_MATCH_MAX,
    CATEGORY_MATCH_MIN,
    CATEGORY_WEIGHT_KEYWORDS,
    DEFAULT_EXPOSURE_RATE,
    EXPOSURE_RATES,
)
from .stl import stl_decompose

SIMULATION_WEEKS = 8
PERIOD_WEEKDAY = "weekday"      # Monday to Thursday
PERIOD_WEEKEND = "weekend"      # Friday to Sunday
PERIOD_HOLIDAY = "holiday"
WEEKDAY_PATTERN = (0.90, 0.88, 0.92, 0.95, 1.10, 1.25, 1.18)  # Mon..Sun multipliers
HOLIDAY_MULTIPLIER = 1.45
HOLIDAY_DAY_INDEXES = (28, 29, 30)     # three-day holiday in the fifth simulated week
WEEKEND_START_WEEKDAY = 4              # Friday index


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def get_exposure_rate(business_circle_type: str) -> float:
    """Location-based exposure rate for the business district type."""
    return EXPOSURE_RATES.get(str(business_circle_type).strip().lower(), DEFAULT_EXPOSURE_RATE)


def get_category_weight(category_name: str) -> float:
    """Match weight of a category, derived from keywords in its name."""
    lowered = category_name.lower()
    for keyword, weight in CATEGORY_WEIGHT_KEYWORDS:
        if keyword in lowered:
            return weight
    return 1.0


def calculate_category_match(categories: Dict[str, float], influence_factor: float) -> float:
    """Category match score: weighted average category weight times the influence factor."""
    total = sum(categories.values())
    if total <= 0:
        base = 1.0
    else:
        weighted = sum(ratio * get_category_weight(name) for name, ratio in categories.items()) / total
        base = _clamp(weighted, CATEGORY_MATCH_MIN, CATEGORY_MATCH_MAX)
    return base * influence_factor


def calculate_subsidized_price(avg_item_price: float, subsidy_rate: float) -> float:
    """Customer unit price after the platform subsidy."""
    return avg_item_price * (1.0 - subsidy_rate)


def calculate_order_conversion_rate(subsidy_rate: float, price_elasticity: float) -> float:
    """Order conversion rate lifted by the price reduction through the elasticity coefficient."""
    rate = BASE_ORDER_CONVERSION_RATE * (1.0 + price_elasticity * subsidy_rate)
    return _clamp(rate, 0.0, 1.0)


def classify_day(index: int) -> str:
    """Classify a simulated day index as weekday, weekend, or holiday."""
    if index in HOLIDAY_DAY_INDEXES:
        return PERIOD_HOLIDAY
    if index % 7 >= WEEKEND_START_WEEKDAY:
        return PERIOD_WEEKEND
    return PERIOD_WEEKDAY


def build_time_period_curves(base_orders: float) -> List[Dict[str, Any]]:
    """Generate weekday, weekend and holiday order volume curves via STL decomposition."""
    total_days = SIMULATION_WEEKS * 7
    day_types = [classify_day(i) for i in range(total_days)]
    raw_series = []
    for i in range(total_days):
        if day_types[i] == PERIOD_HOLIDAY:
            multiplier = HOLIDAY_MULTIPLIER
        else:
            multiplier = WEEKDAY_PATTERN[i % 7]
        raw_series.append(base_orders * multiplier)

    decomposition = stl_decompose(raw_series, period=7)
    fitted = [t + s for t, s in zip(decomposition["trend"], decomposition["seasonal"])]
    mean_fitted = sum(fitted) / len(fitted)
    scale = base_orders / mean_fitted if mean_fitted > 0 else 1.0
    fitted = [value * scale for value in fitted]

    curves: List[Dict[str, Any]] = []
    for period_type in (PERIOD_WEEKDAY, PERIOD_WEEKEND):
        dow_range = range(0, WEEKEND_START_WEEKDAY) if period_type == PERIOD_WEEKDAY \
            else range(WEEKEND_START_WEEKDAY, 7)
        volumes: List[float] = []
        for dow in dow_range:
            samples = [fitted[i] for i in range(total_days)
                       if i % 7 == dow and day_types[i] == period_type]
            volumes.append(sum(samples) / len(samples) if samples else base_orders)
        curves.append({
            "periodType": period_type,
            "dailyOrderVolumes": [round(v, 2) for v in volumes],
            "averageDailyOrders": round(sum(volumes) / len(volumes), 2),
        })

    holiday_values = [fitted[i] for i in HOLIDAY_DAY_INDEXES]
    curves.append({
        "periodType": PERIOD_HOLIDAY,
        "dailyOrderVolumes": [round(v, 2) for v in holiday_values],
        "averageDailyOrders": round(sum(holiday_values) / len(holiday_values), 2),
    })
    return curves


def predict_daily_orders(project: Project) -> Dict[str, Any]:
    """Run the two-tier conversion funnel and the STL time-period model for a project."""
    exposure_rate = get_exposure_rate(project.business_circle_type)
    exposed_customers = project.daily_customers * exposure_rate

    category_match = calculate_category_match(project.categories, project.category_influence_factor)
    in_store_rate = _clamp(project.conversion_rate * category_match, 0.0, 1.0)
    in_store_customers = exposed_customers * in_store_rate

    order_rate = calculate_order_conversion_rate(project.subsidy_rate, project.price_elasticity)
    predicted_orders = in_store_customers * order_rate

    subsidized_price = calculate_subsidized_price(project.avg_item_price, project.subsidy_rate)
    curves = build_time_period_curves(predicted_orders)

    return {
        "exposure_rate": exposure_rate,
        "exposed_customers": exposed_customers,
        "category_match": category_match,
        "in_store_conversion_rate": in_store_rate,
        "in_store_customers": in_store_customers,
        "order_conversion_rate": order_rate,
        "predicted_daily_orders": predicted_orders,
        "subsidized_price": subsidized_price,
        "subsidy_rate": project.subsidy_rate,
        "price_elasticity": project.price_elasticity,
        "algorithm": "Two-tier conversion funnel + STL time-series decomposition",
        "time_period_curves": curves,
    }
