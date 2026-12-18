"""Industry-standard benchmark reference values for critical metrics."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class BenchmarkValue:
    metric_name: str
    value: float
    min_range: float
    max_range: float
    description: str = ""


_BENCHMARK_LIST = (
    BenchmarkValue("conversion_rate", 0.30, 0.20, 0.45,
                   "In-store conversion rate of exposed customers who order"),
    BenchmarkValue("ingredient_cost_ratio", 0.32, 0.28, 0.36,
                   "Ingredient cost as a share of item price"),
    BenchmarkValue("packaging_cost_ratio", 0.04, 0.02, 0.06,
                   "Packaging cost as a share of item price"),
    BenchmarkValue("labor_cost_ratio", 0.25, 0.18, 0.30,
                   "Core labor cost as a share of monthly revenue"),
    BenchmarkValue("rent_cost_ratio", 0.08, 0.05, 0.12,
                   "Rent as a share of monthly revenue"),
    BenchmarkValue("marketing_cost_ratio", 0.04, 0.02, 0.08,
                   "Marketing cost as a share of monthly revenue"),
    BenchmarkValue("commission_rate", 0.18, 0.12, 0.22,
                   "Platform commission rate"),
    BenchmarkValue("platform_fee_rate", 0.03, 0.01, 0.05,
                   "Platform service fee rate"),
    BenchmarkValue("net_profit_margin", 0.12, 0.05, 0.20,
                   "Net profit as a share of monthly revenue"),
    BenchmarkValue("payback_period_months", 24.0, 12.0, 36.0,
                   "Months required to recover the initial investment"),
)

BENCHMARKS: Dict[str, BenchmarkValue] = {b.metric_name: b for b in _BENCHMARK_LIST}


def get_benchmark(metric_name: str) -> Optional[BenchmarkValue]:
    """Return the benchmark for a metric, or None if no benchmark exists."""
    return BENCHMARKS.get(metric_name)


def list_benchmarks() -> List[BenchmarkValue]:
    return list(_BENCHMARK_LIST)


def benchmark_status(metric_name: str, actual: float) -> str:
    """Compare an actual value with its benchmark range.

    Returns "below", "within", "above", or "n/a" when no benchmark exists.
    """
    benchmark = BENCHMARKS.get(metric_name)
    if benchmark is None or actual is None:
        return "n/a"
    if actual != actual:  # NaN
        return "n/a"
    if actual < benchmark.min_range:
        return "below"
    if actual > benchmark.max_range:
        return "above"
    return "within"
