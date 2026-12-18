"""Industry benchmark values for critical metrics."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional

INDUSTRY_NAME = "Chinese chain restaurant (fast casual)"


@dataclass(frozen=True)
class Benchmark:
    metricName: str
    benchmarkValue: float
    industry: str
    higherIsBetter: bool


_RAW_BENCHMARKS = (
    ("gross_profit_margin", 0.60, True),
    ("net_profit_margin", 0.10, True),
    ("conversion_rate", 0.35, True),
    ("ingredient_cost_ratio", 0.32, False),
    ("packaging_cost_ratio", 0.04, False),
    ("platform_fee_rate", 0.06, False),
    ("rent_to_revenue", 0.10, False),
    ("labor_to_revenue", 0.25, False),
    ("payback_months", 24.0, False),
)

BENCHMARKS: Dict[str, Benchmark] = {
    name: Benchmark(name, value, INDUSTRY_NAME, higher)
    for name, value, higher in _RAW_BENCHMARKS
}


def get_benchmark(metric_name: str) -> Optional[Benchmark]:
    return BENCHMARKS.get(metric_name)


def meets_benchmark(metric_name: str, value: float) -> Optional[bool]:
    """True if value meets the benchmark, False if not, None if no benchmark exists."""
    bench = get_benchmark(metric_name)
    if bench is None:
        return None
    if value is None or math.isnan(value):
        return False
    if bench.higherIsBetter:
        return value >= bench.benchmarkValue
    return value <= bench.benchmarkValue
