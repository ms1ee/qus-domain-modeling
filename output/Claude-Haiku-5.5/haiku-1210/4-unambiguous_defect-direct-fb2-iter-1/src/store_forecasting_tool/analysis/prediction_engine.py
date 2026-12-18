"""Order volume forecasting engine.

Three-tier conversion chain:
    exposure (location factor) -> in-store conversion (category match)
    -> order conversion (price sensitivity and platform subsidy elasticity)
Daily fluctuation curves for weekdays, weekends and holidays are derived
with a multiplicative STL-style decomposition (trend + seasonal component).
"""

from __future__ import annotations

from ..core.project_models import Project

BASE_ORDER_CONVERSION = 0.70
BENCHMARK_PRICE = 35.0
PRICE_SENSITIVITY = 0.5
MAX_ORDER_CONVERSION = 0.95
MAX_SUBSIDY_RATE = 0.5
HOLIDAY_UPLIFT = 1.30
HISTORY_WEEKS = 8
STL_PERIOD = 7
TREND_GROWTH_PER_DAY = 0.004

# Keyword -> location exposure factor (first match wins).
LOCATION_FACTORS: tuple[tuple[str, float], ...] = (
    ("transport", 1.30),
    ("cbd", 1.25),
    ("business", 1.25),
    ("commercial", 1.15),
    ("university", 1.10),
    ("campus", 1.10),
    ("mixed", 1.05),
    ("residential", 1.00),
    ("scenic", 0.95),
    ("tourism", 0.95),
)
DEFAULT_LOCATION_FACTOR = 1.0

# Keyword -> (weekday multiplier, weekend multiplier) used to synthesise the
# weekly demand shape when no historical sales series is available.
WEEKLY_PATTERNS: tuple[tuple[str, tuple[float, float]], ...] = (
    ("cbd", (1.12, 0.78)),
    ("business", (1.12, 0.78)),
    ("university", (1.05, 0.95)),
    ("campus", (1.05, 0.95)),
    ("residential", (0.95, 1.12)),
    ("scenic", (0.85, 1.25)),
    ("tourism", (0.85, 1.25)),
    ("transport", (1.08, 0.90)),
)
DEFAULT_WEEKLY_PATTERN = (1.0, 1.05)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _lookup(text: str, table, default):
    key = str(text or "").strip().lower()
    for keyword, value in table:
        if keyword in key:
            return value
    return default


def location_factor(business_circle_type: str) -> float:
    """Exposure multiplier derived from the business district type."""
    return float(_lookup(business_circle_type, LOCATION_FACTORS, DEFAULT_LOCATION_FACTOR))


def weekly_pattern(business_circle_type: str) -> tuple[float, float]:
    """Return (weekday, weekend) demand multipliers for the district type."""
    return _lookup(business_circle_type, WEEKLY_PATTERNS, DEFAULT_WEEKLY_PATTERN)


def category_diversity(categories: dict[str, float]) -> float:
    """Diversity index in [0, 1] from normalised category shares (1 - HHI, rescaled)."""
    values = [v for v in categories.values() if v > 0]
    count = len(values)
    if count <= 1:
        return 0.0
    total = sum(values)
    hhi = sum((v / total) ** 2 for v in values)
    return _clamp((1.0 - hhi) / (1.0 - 1.0 / count), 0.0, 1.0)


def category_match_factor(diversity: float) -> float:
    """In-store conversion multiplier from category match (0.9 to 1.1)."""
    return 0.9 + 0.2 * _clamp(diversity, 0.0, 1.0)


def build_weekly_history(level: float, business_circle_type: str, weeks: int = HISTORY_WEEKS) -> list[float]:
    """Synthesise a daily demand series (day 0 is a Monday) for decomposition."""
    weekday_mult, weekend_mult = weekly_pattern(business_circle_type)
    history: list[float] = []
    for day in range(weeks * 7):
        pattern = weekday_mult if day % 7 < 5 else weekend_mult
        history.append(level * pattern * (1.0 + TREND_GROWTH_PER_DAY * day))
    return history


def decompose_stl(series: list[float], period: int = STL_PERIOD) -> tuple[list[float], list[float]]:
    """Simplified multiplicative STL-style decomposition.

    Trend is a centred moving average over one full period (edges are held
    flat). The seasonal component is the mean of observed/trend ratios per
    position in the period, normalised to average 1.

    Returns ``(trend, seasonal_index)`` where ``seasonal_index`` has ``period`` items.
    """
    n = len(series)
    if n < 2 * period:
        raise ValueError("series is too short for the requested period")
    half = period // 2

    trend: list[float | None] = [None] * n
    for i in range(half, n - half):
        trend[i] = sum(series[i - half: i + half + 1]) / period

    first = next(i for i in range(n) if trend[i] is not None)
    last = max(i for i in range(n) if trend[i] is not None)
    for i in range(first):
        trend[i] = trend[first]
    for i in range(last + 1, n):
        trend[i] = trend[last]
    filled = [float(t) for t in trend]  # all entries are now numeric

    sums = [0.0] * period
    counts = [0] * period
    for i in range(n):
        if filled[i] > 0:
            sums[i % period] += series[i] / filled[i]
            counts[i % period] += 1
    raw = [sums[d] / counts[d] if counts[d] else 1.0 for d in range(period)]
    centre = sum(raw) / period
    seasonal = [r / centre for r in raw] if centre > 0 else [1.0] * period
    return filled, seasonal


def _build_daily_curve(level: float, business_circle_type: str) -> dict:
    if level <= 0:
        zero = [0.0] * 7
        return {
            "weekday_orders": 0.0,
            "weekend_orders": 0.0,
            "holiday_orders": 0.0,
            "weekly_profile": zero,
            "seasonal_index": [1.0] * 7,
        }
    history = build_weekly_history(level, business_circle_type)
    _, seasonal = decompose_stl(history, STL_PERIOD)
    weekday_index = sum(seasonal[:5]) / 5.0
    weekend_index = sum(seasonal[5:]) / 2.0
    return {
        "weekday_orders": level * weekday_index,
        "weekend_orders": level * weekend_index,
        "holiday_orders": level * weekend_index * HOLIDAY_UPLIFT,
        "weekly_profile": [level * s for s in seasonal],
        "seasonal_index": list(seasonal),
    }


def predict_daily_orders(project: Project) -> dict:
    """Predict average daily orders through the three-tier conversion chain.

    Returns a dict with (among others) ``predicted_daily_orders`` (weekly
    average), ``effective_unit_price`` (customer unit price after subsidy) and
    ``weekday_orders`` / ``weekend_orders`` / ``holiday_orders`` curve values.
    """
    subsidy = _clamp(float(project.subsidy_rate), 0.0, MAX_SUBSIDY_RATE)
    elasticity = max(0.0, float(project.price_elasticity))
    list_price = max(float(project.avg_item_price), 1e-6)

    # Tier 1: exposure from location factors.
    loc = location_factor(project.business_circle_type)
    exposure = max(0.0, float(project.daily_customers)) * loc

    # Tier 2: in-store conversion from category match.
    diversity = category_diversity(project.normalized_categories())
    match = category_match_factor(diversity)
    in_store = _clamp(float(project.conversion_rate) * match, 0.0, 1.0)

    # Tier 3: order conversion from price sensitivity and subsidy elasticity.
    effective_price = list_price * (1.0 - subsidy)
    price_factor = (list_price / BENCHMARK_PRICE) ** (-PRICE_SENSITIVITY)
    subsidy_uplift = (1.0 - subsidy) ** (-elasticity)
    order_conversion = _clamp(
        BASE_ORDER_CONVERSION * price_factor * subsidy_uplift, 0.0, MAX_ORDER_CONVERSION
    )

    base_orders = exposure * in_store * order_conversion
    category_factor = float(project.category_influence_factor)
    predicted = base_orders * category_factor

    curve = _build_daily_curve(predicted, project.business_circle_type)

    result = {
        "exposure": float(exposure),
        "location_factor": float(loc),
        "category_diversity": float(diversity),
        "category_match_factor": float(match),
        "in_store_conversion": float(in_store),
        "subsidy_rate": float(subsidy),
        "price_elasticity": float(elasticity),
        "subsidy_uplift": float(subsidy_uplift),
        "effective_unit_price": float(effective_price),
        "price_factor": float(price_factor),
        "order_conversion": float(order_conversion),
        "base_daily_orders": float(base_orders),
        "category_influence_factor": float(category_factor),
        "predicted_daily_orders": float(predicted),
        "weekday_orders": float(curve["weekday_orders"]),
        "weekend_orders": float(curve["weekend_orders"]),
        "holiday_orders": float(curve["holiday_orders"]),
        "weekly_profile": [float(v) for v in curve["weekly_profile"]],
        "seasonal_index": [float(v) for v in curve["seasonal_index"]],
    }
    return result
