"""Industry benchmark values used for comparison and improvement suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

INDUSTRY_SOURCE = "Indicative chain-restaurant industry planning benchmark"


@dataclass(frozen=True)
class BenchmarkValue:
    """A reference value for a critical metric."""

    metric_name: str
    value: float
    source: str = INDUSTRY_SOURCE


_BENCHMARK_LIST = (
    BenchmarkValue("gross_profit_margin", 0.60),
    BenchmarkValue("ingredient_cost_ratio", 0.32),
    BenchmarkValue("packaging_cost_ratio", 0.04),
    BenchmarkValue("labor_cost_ratio", 0.22),
    BenchmarkValue("rent_cost_ratio", 0.10),
    BenchmarkValue("marketing_cost_ratio", 0.05),
    BenchmarkValue("conversion_rate", 0.20),
    BenchmarkValue("payback_period_months", 18.0),
)

BENCHMARKS: Dict[str, BenchmarkValue] = {b.metric_name: b for b in _BENCHMARK_LIST}


def get_benchmark(metric_name: str) -> float:
    """Return the benchmark value for a metric name."""
    return BENCHMARKS[metric_name].value
