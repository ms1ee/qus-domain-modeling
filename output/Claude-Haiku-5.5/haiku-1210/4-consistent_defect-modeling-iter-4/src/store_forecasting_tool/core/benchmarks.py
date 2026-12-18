"""Industry benchmark values used for comparison and suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class BenchmarkValue:
    """A named industry benchmark."""

    metric_name: str
    value: float


INDUSTRY_BENCHMARKS: Dict[str, float] = {
    "gross_profit_margin": 0.60,
    "ingredient_cost_ratio": 0.30,
    "packaging_cost_ratio": 0.05,
    "rent_to_revenue": 0.10,
    "labor_to_revenue": 0.25,
    "marketing_to_revenue": 0.05,
    "channel_fee_rate": 0.25,
    "conversion_rate": 0.30,
    "net_profit_margin": 0.10,
    "payback_period_months": 18.0,
}


def get_benchmark(metric_name: str) -> float:
    """Return the benchmark value for a metric name."""
    if metric_name not in INDUSTRY_BENCHMARKS:
        raise KeyError(f"Unknown benchmark metric: {metric_name}")
    return INDUSTRY_BENCHMARKS[metric_name]


def get_benchmarks() -> List[BenchmarkValue]:
    """Return all industry benchmarks as BenchmarkValue objects."""
    return [BenchmarkValue(metric_name=k, value=v) for k, v in INDUSTRY_BENCHMARKS.items()]
