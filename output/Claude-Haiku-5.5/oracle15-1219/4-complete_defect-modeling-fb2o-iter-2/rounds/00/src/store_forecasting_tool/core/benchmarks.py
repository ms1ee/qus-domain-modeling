"""Industry benchmark values used to compare project metrics."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    industry_value: float
    source: str
    higher_is_better: bool = False


INDUSTRY_BENCHMARKS: tuple[Benchmark, ...] = (
    Benchmark(
        "ingredient_cost_ratio", 0.32,
        "Chain restaurant industry, typical range 28%-35% of revenue",
    ),
    Benchmark(
        "packaging_cost_ratio", 0.04,
        "Takeaway-oriented chain restaurants, typical range 3%-6% of revenue",
    ),
    Benchmark(
        "labor_cost_ratio", 0.25,
        "Chain restaurant operations, typical range 20%-30% of revenue",
    ),
    Benchmark(
        "rent_cost_ratio", 0.10,
        "Mall and street-front stores, typical range 8%-15% of revenue",
    ),
    Benchmark(
        "gross_profit_margin", 65.0,
        "Gross margin after ingredients and packaging (percent)",
        higher_is_better=True,
    ),
    Benchmark(
        "conversion_rate", 0.45,
        "Order conversion of exposed customers (fraction)",
        higher_is_better=True,
    ),
    Benchmark(
        "payback_period_months", 24.0,
        "Typical franchise payback target (months)",
    ),
)


def get_benchmark(metric_name: str) -> Optional[Benchmark]:
    """Return the benchmark for a metric, or None when there is none."""
    for benchmark in INDUSTRY_BENCHMARKS:
        if benchmark.metric_name == metric_name:
            return benchmark
    return None


def benchmark_value(metric_name: str) -> float:
    """Return the industry value for a metric; raises KeyError when unknown."""
    benchmark = get_benchmark(metric_name)
    if benchmark is None:
        raise KeyError(f"No benchmark for metric '{metric_name}'")
    return benchmark.industry_value


def compare_with_benchmark(metric_name: str, value: float) -> str:
    """Describe how a value compares with its industry benchmark."""
    benchmark = get_benchmark(metric_name)
    if benchmark is None or not math.isfinite(value):
        return "No benchmark"
    if math.isclose(value, benchmark.industry_value, rel_tol=0.05):
        return "In line with benchmark"
    above = value > benchmark.industry_value
    better = above if benchmark.higher_is_better else not above
    return "Better than benchmark" if better else "Worse than benchmark"
