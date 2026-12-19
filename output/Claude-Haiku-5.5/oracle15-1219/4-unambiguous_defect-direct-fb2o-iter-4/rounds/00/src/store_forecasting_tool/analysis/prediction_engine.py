"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor x passing customers)
      -> in-store conversion rate (base rate x category match x category influence)
      -> order conversion rate (base conversion x price-elasticity volume lift)
Platform subsidies reduce the customer unit price and raise volume through the
price elasticity coefficient. Weekly, weekend and holiday order curves are built
from an STL-style decomposition of a simulated eight-week demand history.
"""

from __future__ import annotations

from statistics import mean

from ..core.project_models import Project
from .time_series import decompose

LOCATION_FACTORS: dict[str, float] = {
    "transport hub": 1.25,
    "commercial": 1.20,
    "tourist": 1.15,
    "office": 1.15,
    "university": 1.10,
    "residential": 1.00,
    "community": 0.95,
    "industrial": 0.85,
}
DEFAULT_LOCATION_FACTOR = 1.0
BASE_INSTORE_CONVERSION = 0.30
MAX_PLATFORM_SUBSIDY = 0.5

# Relative demand by weekday, Monday first (normalised to a mean of 1.0 below).
WEEKLY_PROFILE = (0.90, 0.92, 0.94, 0.96, 1.08, 1.22, 1.16)
HISTORY_WEEKS = 8
# Holiday calendar stub: days whose index modulo the cycle is in the offsets are holidays.
HOLIDAY_CYCLE_DAYS = 28
HOLIDAY_DAY_OFFSETS = (0, 1, 2)
SIMULATED_HOLIDAY_UPLIFT = 1.35


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    key = str(business_circle_type).strip().lower()
    if key in LOCATION_FACTORS:
        return LOCATION_FACTORS[key]
    for name, factor in LOCATION_FACTORS.items():
        if name in key:
            return factor
    return DEFAULT_LOCATION_FACTOR


def category_match_factor(categories: dict[str, float]) -> float:
    """In-store conversion multiplier from category balance (0.9 to 1.1)."""
    weights = [max(0.0, float(v)) for v in categories.values()]
    total = sum(weights)
    if not weights or total <= 0:
        return 1.0
    if len(weights) == 1:
        return 0.9
    shares = [w / total for w in weights]
    hhi = sum(s * s for s in shares)
    balance = _clamp((1.0 - hhi) / (1.0 - 1.0 / len(weights)), 0.0, 1.0)
    return 0.9 + 0.2 * balance


def _synthetic_history(base_orders: float) -> list[float]:
    """Simulate a daily order history from the weekly profile and holiday uplift."""
    norm = sum(WEEKLY_PROFILE) / len(WEEKLY_PROFILE)
    history: list[float] = []
    for day in range(HISTORY_WEEKS * 7):
        value = base_orders * WEEKLY_PROFILE[day % 7] / norm
        if day % HOLIDAY_CYCLE_DAYS in HOLIDAY_DAY_OFFSETS:
            value *= SIMULATED_HOLIDAY_UPLIFT
        history.append(value)
    return history


def build_order_curves(base_orders: float) -> dict:
    """Build weekly, weekday/weekend and holiday order curves using STL decomposition."""
    base = max(0.0, float(base_orders))
    if base <= 0:
        return {
            "weekly_order_curve": [0.0] * 7,
            "period_order_curves": {"weekday": 0.0, "weekend": 0.0, "holiday": 0.0},
            "holiday_uplift": 1.0,
        }

    history = _synthetic_history(base)
    decomposition = decompose(history, period=7)
    seasonal = decomposition["seasonal"]
    level = mean(history)

    weekly_factors = [(level + seasonal[p]) / level for p in range(7)]
    weekly_curve = [base * f for f in weekly_factors]

    holiday_indexes = {
        i for i in range(len(history)) if i % HOLIDAY_CYCLE_DAYS in HOLIDAY_DAY_OFFSETS
    }
    adjusted = [history[i] / (1.0 + seasonal[i] / level) for i in range(len(history))]
    holiday_values = [adjusted[i] for i in holiday_indexes]
    normal_values = [adjusted[i] for i in range(len(history)) if i not in holiday_indexes]
    if holiday_values and normal_values and mean(normal_values) > 0:
        uplift = _clamp(mean(holiday_values) / mean(normal_values), 1.0, 3.0)
    else:
        uplift = 1.0

    return {
        "weekly_order_curve": weekly_curve,
        "period_order_curves": {
            "weekday": mean(weekly_curve[:5]),
            "weekend": mean(weekly_curve[5:]),
            "holiday": base * uplift,
        },
        "holiday_uplift": uplift,
    }


def predict_daily_orders(project: Project) -> dict:
    """Forecast average daily orders and related demand indicators for a project."""
    scenario = project.scenario
    subsidy = _clamp(float(scenario.get("platform_subsidy_rate", 0.05)), 0.0, MAX_PLATFORM_SUBSIDY)
    elasticity = max(0.0, float(scenario.get("price_elasticity", 1.5)))
    category_influence = max(0.0, float(scenario.get("category_influence_factor", 1.0)))

    # Tier 1: exposure from location factors.
    loc = location_factor(project.business_circle_type)
    exposure = max(0.0, project.daily_customers) * loc

    # Tier 2: in-store conversion from category match.
    category_match = category_match_factor(project.categories) * category_influence
    instore_rate = _clamp(BASE_INSTORE_CONVERSION * category_match, 0.0, 1.0)

    # Tier 3: order conversion with price-sensitivity volume lift.
    volume_lift = 1.0 + elasticity * subsidy
    order_rate = _clamp(project.conversion_rate * volume_lift, 0.0, 1.0)

    base_orders = exposure * instore_rate * order_rate
    customer_unit_price = project.avg_item_price * (1.0 - subsidy)
    curves = build_order_curves(base_orders)

    return {
        "exposure": exposure,
        "location_factor": loc,
        "category_match_factor": category_match,
        "instore_conversion_rate": instore_rate,
        "order_conversion_rate": order_rate,
        "platform_subsidy_rate": subsidy,
        "price_elasticity": elasticity,
        "volume_lift": volume_lift,
        "category_influence_factor": category_influence,
        "customer_unit_price": customer_unit_price,
        "predicted_daily_orders": base_orders,
        "weekly_order_curve": curves["weekly_order_curve"],
        "period_order_curves": curves["period_order_curves"],
        "holiday_uplift": curves["holiday_uplift"],
    }
