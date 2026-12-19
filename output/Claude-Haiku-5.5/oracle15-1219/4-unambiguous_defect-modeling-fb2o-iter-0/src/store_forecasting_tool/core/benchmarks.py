"""Industry benchmark values used to contextualise store metrics."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    min_value: float
    max_value: float


BENCHMARKS: Dict[str, BenchmarkValue] = {
    b.metric_name: b
    for b in (
        BenchmarkValue("gross_profit_margin", 0.68, 0.60, 0.75),
        BenchmarkValue("net_profit_margin", 0.15, 0.10, 0.20),
        BenchmarkValue("ingredient_cost_ratio", 0.30, 0.25, 0.35),
        BenchmarkValue("packaging_cost_ratio", 0.03, 0.02, 0.05),
        BenchmarkValue("rent_ratio", 0.08, 0.05, 0.12),
        BenchmarkValue("labor_ratio", 0.25, 0.20, 0.30),
        BenchmarkValue("commission_rate", 0.15, 0.10, 0.25),
        BenchmarkValue("conversion_rate", 0.30, 0.20, 0.50),
        BenchmarkValue("payback_period_months", 18.0, 12.0, 24.0),
    )
}


def get_benchmark(metric_name: str) -> BenchmarkValue:
    if metric_name not in BENCHMARKS:
        raise KeyError(f"Unknown benchmark metric: {metric_name}")
    return BENCHMARKS[metric_name]


def list_benchmarks() -> List[BenchmarkValue]:
    return list(BENCHMARKS.values())


def compare_with_benchmark(metric_name: str, actual: float) -> str:
    """Describe where an actual value sits relative to its benchmark range."""
    bench = get_benchmark(metric_name)
    if actual < bench.min_value:
        return "below benchmark range"
    if actual > bench.max_value:
        return "above benchmark range"
    return "within benchmark range"
