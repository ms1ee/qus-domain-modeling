"""Industry benchmark values used for input checks and result comparisons."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    benchmark_value: float
    low: float
    high: float
    unit: str = "ratio"


BENCHMARKS: dict[str, Benchmark] = {
    b.metric_name: b
    for b in (
        Benchmark("ingredient_cost_ratio", 0.32, 0.28, 0.36),
        Benchmark("packaging_cost_ratio", 0.05, 0.03, 0.08),
        Benchmark("conversion_rate", 0.35, 0.25, 0.45),
        Benchmark("commission_rate", 0.15, 0.10, 0.20),
        Benchmark("platform_fee_rate", 0.06, 0.03, 0.10),
        Benchmark("gross_profit_margin", 0.65, 0.55, 0.75),
        Benchmark("net_profit_margin", 0.10, 0.05, 0.15),
        Benchmark("labor_cost_ratio", 0.25, 0.20, 0.30),
        Benchmark("rent_cost_ratio", 0.10, 0.05, 0.15),
        Benchmark("payback_period_months", 24.0, 12.0, 36.0, "months"),
    )
}


def get_benchmark(metric_name: str) -> Benchmark | None:
    """Return the benchmark for a metric, or None if no benchmark exists."""
    return BENCHMARKS.get(metric_name)


def format_metric(metric_name: str, value: float) -> str:
    """Format a metric value according to its unit."""
    bench = BENCHMARKS.get(metric_name)
    if bench is not None and bench.unit == "months":
        return f"{value:.1f} months"
    return f"{value:.1%}"


def benchmark_warnings(values: dict) -> list[str]:
    """Compare metric values against industry ranges and return warning messages."""
    warnings: list[str] = []
    for metric, value in values.items():
        bench = BENCHMARKS.get(metric)
        if bench is None or value is None or not math.isfinite(value):
            continue
        if not bench.low <= value <= bench.high:
            warnings.append(
                f"{metric} = {format_metric(metric, value)} is outside the industry range "
                f"{format_metric(metric, bench.low)} - {format_metric(metric, bench.high)} "
                f"(benchmark {format_metric(metric, bench.benchmark_value)})."
            )
    return warnings
