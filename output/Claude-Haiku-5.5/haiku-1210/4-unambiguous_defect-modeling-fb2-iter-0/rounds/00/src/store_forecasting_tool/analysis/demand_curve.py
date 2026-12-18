"""Order volume fluctuation curves built with a simplified STL-style decomposition.

The decomposition separates a daily order history into trend, weekly seasonal
and residual components (seasonal-trend decomposition by moving averages, as
in STL, using a non-iterative LOESS-free implementation). Seasonal indices are
then turned into fluctuation curves for weekday, weekend and holiday periods.
"""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Dict, List

WEEKDAY_PATTERN = (0.90, 0.92, 0.95, 1.00, 1.12, 1.30, 1.22)  # Mon .. Sun
HOLIDAY_UPLIFT = 1.35
HISTORY_WEEKS = 8
NOISE_SIGMA = 0.03
RANDOM_SEED = 20240101
SEASONAL_PERIOD = 7
DECOMPOSITION_METHOD = "STL-style seasonal-trend decomposition (weekly period)"


@dataclass
class DemandCurve:
    """Order fluctuation curve for one period type."""

    period_type: str
    decomposition_method: str
    fluctuation_values: List[float] = field(default_factory=list)

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def generate_order_history(base_orders: float, weeks: int = HISTORY_WEEKS, seed: int = RANDOM_SEED) -> List[float]:
    """Create a deterministic synthetic daily order history starting on a Monday."""
    rng = random.Random(seed)
    history: List[float] = []
    for day in range(weeks * SEASONAL_PERIOD):
        pattern = WEEKDAY_PATTERN[day % SEASONAL_PERIOD]
        noise = 1.0 + rng.gauss(0.0, NOISE_SIGMA)
        history.append(max(base_orders * pattern * noise, 0.0))
    return history


def stl_decompose(series: List[float], period: int = SEASONAL_PERIOD) -> Dict[str, List[float]]:
    """Decompose a series into trend, seasonal and residual components."""
    n = len(series)
    half = period // 2
    trend: List[float] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        trend.append(sum(series[lo:hi]) / (hi - lo))

    detrended = [s - t for s, t in zip(series, trend)]
    seasonal_index: List[float] = []
    for k in range(period):
        values = detrended[k::period]
        seasonal_index.append(sum(values) / len(values) if values else 0.0)
    center = sum(seasonal_index) / period
    seasonal_index = [v - center for v in seasonal_index]

    seasonal = [seasonal_index[i % period] for i in range(n)]
    residual = [s - t - se for s, t, se in zip(series, trend, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "residual": residual}


def build_demand_curves(base_orders: float) -> List[DemandCurve]:
    """Build weekday, weekend and holiday fluctuation curves (ratios to the average level)."""
    if base_orders <= 0:
        return [
            DemandCurve("weekday", DECOMPOSITION_METHOD, [1.0] * 5),
            DemandCurve("weekend", DECOMPOSITION_METHOD, [1.0] * 2),
            DemandCurve("holiday", DECOMPOSITION_METHOD, [HOLIDAY_UPLIFT] * SEASONAL_PERIOD),
        ]

    history = generate_order_history(base_orders)
    components = stl_decompose(history)
    level = sum(history) / len(history)
    ratios = [(level + components["seasonal"][d]) / level for d in range(SEASONAL_PERIOD)]

    weekday = [round(r, 4) for r in ratios[:5]]
    weekend = [round(r, 4) for r in ratios[5:]]
    holiday = [round(r * HOLIDAY_UPLIFT, 4) for r in ratios]
    return [
        DemandCurve("weekday", DECOMPOSITION_METHOD, weekday),
        DemandCurve("weekend", DECOMPOSITION_METHOD, weekend),
        DemandCurve("holiday", DECOMPOSITION_METHOD, holiday),
    ]
