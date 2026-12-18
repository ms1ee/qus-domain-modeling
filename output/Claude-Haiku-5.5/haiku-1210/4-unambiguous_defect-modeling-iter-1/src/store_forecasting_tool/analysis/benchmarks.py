"""Industry benchmark values used to judge key metrics.

These are indicative rules of thumb for chain restaurant satellite stores and
can be tuned by the user; they are not statistical facts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    source: str
    higher_is_better: bool = True


BENCHMARKS: Dict[str, BenchmarkValue] = {
    "gross_profit_margin": BenchmarkValue(
        "gross_profit_margin", 0.60,
        "Chain QSR rule of thumb: food and packaging cost about 35-40% of sales",
        higher_is_better=True,
    ),
    "net_profit_margin": BenchmarkValue(
        "net_profit_margin", 0.10,
        "Mature chain restaurant operating margin, indicative",
        higher_is_better=True,
    ),
    "ingredient_cost_ratio": BenchmarkValue(
        "ingredient_cost_ratio", 0.35,
        "Chain restaurant food cost target: 28-35% of sales",
        higher_is_better=False,
    ),
    "rent_to_revenue": BenchmarkValue(
        "rent_to_revenue", 0.10,
        "Rule of thumb: rent should not exceed 10% of sales",
        higher_is_better=False,
    ),
    "labor_to_revenue": BenchmarkValue(
        "labor_to_revenue", 0.25,
        "Chain restaurant labor cost target: 20-30% of sales",
        higher_is_better=False,
    ),
    "marketing_to_revenue": BenchmarkValue(
        "marketing_to_revenue", 0.05,
        "Rule of thumb: marketing spend about 3-5% of sales",
        higher_is_better=False,
    ),
    "conversion_rate": BenchmarkValue(
        "conversion_rate", 0.30,
        "Typical in-store conversion of exposed guests in urban chain stores",
        higher_is_better=True,
    ),
    "payback_period_months": BenchmarkValue(
        "payback_period_months", 24.0,
        "Typical satellite store payback target: 24 months",
        higher_is_better=False,
    ),
}


def get_benchmark(metric_name: str) -> BenchmarkValue:
    """Return the benchmark for a metric name."""
    return BENCHMARKS[metric_name]
