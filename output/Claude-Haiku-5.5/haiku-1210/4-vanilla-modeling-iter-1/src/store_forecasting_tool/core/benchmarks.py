"""Industry benchmark values used to compare store metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional


@dataclass(frozen=True)
class Benchmark:
    """Industry reference for a metric: typical value and acceptable range."""

    metric_name: str
    industry_value: float
    min_value: float
    max_value: float


INDUSTRY_BENCHMARKS: Dict[str, Benchmark] = {
    bench.metric_name: bench
    for bench in (
        Benchmark("gross_profit_margin", 0.65, 0.55, 0.72),
        Benchmark("conversion_rate", 0.35, 0.20, 0.50),
        Benchmark("ingredient_cost_ratio", 0.32, 0.28, 0.36),
        Benchmark("packaging_cost_ratio", 0.05, 0.03, 0.08),
        Benchmark("commission_rate", 0.15, 0.10, 0.20),
        Benchmark("platform_fee_rate", 0.06, 0.03, 0.10),
        Benchmark("labor_cost_ratio", 0.25, 0.20, 0.30),
        Benchmark("rent_cost_ratio", 0.08, 0.05, 0.12),
        Benchmark("net_profit_margin", 0.10, 0.05, 0.15),
        Benchmark("payback_period_months", 18.0, 12.0, 30.0),
    )
}


def get_benchmark(metric_name: str) -> Optional[Benchmark]:
    """Return the benchmark for a metric, or None if none is defined."""
    return INDUSTRY_BENCHMARKS.get(metric_name)


def compare_with_benchmark(metric_name: str, value: float) -> str:
    """Compare a value to its benchmark range.

    Returns "below range", "within range", "above range" or "no benchmark".
    """
    bench = get_benchmark(metric_name)
    if bench is None:
        return "no benchmark"
    if value < bench.min_value:
        return "below range"
    if value > bench.max_value:
        return "above range"
    return "within range"


def describe_benchmark(metric_name: str) -> str:
    """Human-readable description of a benchmark range."""
    bench = get_benchmark(metric_name)
    if bench is None:
        return "no industry benchmark available"
    return (
        f"industry typical {bench.industry_value:g}, "
        f"acceptable range {bench.min_value:g} - {bench.max_value:g}"
    )
