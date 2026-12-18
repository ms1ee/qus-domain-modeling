"""Industry-standard benchmark values for critical store metrics."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class Benchmark:
    metric_name: str
    reference_value: float
    industry_standard: str
    higher_is_better: bool = True


BENCHMARKS: Dict[str, Benchmark] = {
    "gross_profit_margin": Benchmark(
        "gross_profit_margin", 0.60,
        "Chain quick-service restaurants typically keep gross margin at or above 60%",
        True,
    ),
    "net_profit_margin": Benchmark(
        "net_profit_margin", 0.10,
        "Mature chain restaurant stores typically reach a net margin of 10% or more",
        True,
    ),
    "labor_cost_ratio": Benchmark(
        "labor_cost_ratio", 0.25,
        "Labor cost should not exceed 25% of revenue",
        False,
    ),
    "rent_cost_ratio": Benchmark(
        "rent_cost_ratio", 0.10,
        "Rent should stay below 10% of revenue",
        False,
    ),
    "marketing_cost_ratio": Benchmark(
        "marketing_cost_ratio", 0.08,
        "Promotional expenses should stay below 8% of revenue",
        False,
    ),
    "channel_cost_ratio": Benchmark(
        "channel_cost_ratio", 0.25,
        "Commission and platform fees should stay below 25% of revenue",
        False,
    ),
    "conversion_rate": Benchmark(
        "conversion_rate", 0.25,
        "In-store conversion rate is typically 25% or higher for healthy stores",
        True,
    ),
    "payback_period_months": Benchmark(
        "payback_period_months", 24.0,
        "Store investment should pay back within 24 months",
        False,
    ),
}


def get_benchmark(metric_name: str) -> Benchmark:
    try:
        return BENCHMARKS[metric_name]
    except KeyError as exc:
        raise KeyError(f"unknown benchmark metric: {metric_name}") from exc


def meets_benchmark(metric_name: str, value: float) -> bool:
    """Return True when the value satisfies the benchmark direction."""
    benchmark = get_benchmark(metric_name)
    value = float(value)
    if math.isnan(value):
        return False
    if benchmark.higher_is_better:
        return value >= benchmark.reference_value
    return value <= benchmark.reference_value


def benchmark_gap(metric_name: str, value: float) -> float:
    """Relative deviation of the value from the benchmark (capped at 10)."""
    benchmark = get_benchmark(metric_name)
    if benchmark.reference_value == 0:
        return 1.0
    gap = abs(float(value) - benchmark.reference_value) / abs(benchmark.reference_value)
    if math.isnan(gap):
        return 10.0
    return min(gap, 10.0)
