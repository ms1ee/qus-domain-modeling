"""Industry benchmark values used for KPI comparison and validation prompts."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkValue:
    """A single industry benchmark for a critical metric."""

    metric_name: str
    industry_value: float
    unit: str
    higher_is_better: bool
    description: str = ""


_BENCHMARK_LIST = (
    BenchmarkValue("gross_profit_margin", 60.0, "%", True,
                   "Gross profit margin (revenue minus ingredient and packaging costs), in percent"),
    BenchmarkValue("net_profit_margin", 10.0, "%", True,
                   "Store net profit margin, in percent"),
    BenchmarkValue("ingredient_cost_ratio", 0.30, "ratio", False,
                   "Ingredient cost as a share of revenue"),
    BenchmarkValue("packaging_cost_ratio", 0.05, "ratio", False,
                   "Packaging cost as a share of revenue"),
    BenchmarkValue("commission_rate", 0.18, "ratio", False,
                   "Platform commission as a share of revenue"),
    BenchmarkValue("labor_cost_ratio", 0.25, "ratio", False,
                   "Monthly labor cost as a share of revenue"),
    BenchmarkValue("rent_cost_ratio", 0.10, "ratio", False,
                   "Monthly rent as a share of revenue"),
    BenchmarkValue("conversion_rate", 0.25, "ratio", True,
                   "In-store conversion rate of exposed customers"),
    BenchmarkValue("payback_period_months", 24.0, "months", False,
                   "Investment payback period"),
)

INDUSTRY_BENCHMARKS: dict[str, BenchmarkValue] = {bm.metric_name: bm for bm in _BENCHMARK_LIST}


def get_benchmark(metric_name: str) -> BenchmarkValue | None:
    """Return the benchmark for a metric, or None when no benchmark is defined."""
    return INDUSTRY_BENCHMARKS.get(metric_name)


def meets_benchmark(metric_name: str, value: float) -> bool | None:
    """Return True/False whether value meets the benchmark, or None if no benchmark exists."""
    benchmark = get_benchmark(metric_name)
    if benchmark is None:
        return None
    if benchmark.higher_is_better:
        return value >= benchmark.industry_value
    return value <= benchmark.industry_value


def format_metric_value(metric_name: str, value: float | None) -> str:
    """Format a metric value according to its benchmark unit."""
    if value is None:
        return "N/A"
    if isinstance(value, float) and math.isinf(value):
        return "N/A"
    benchmark = get_benchmark(metric_name)
    unit = benchmark.unit if benchmark else ""
    if unit == "%":
        return f"{value:.2f}%"
    if unit == "ratio":
        return f"{value * 100:.2f}%"
    if unit == "months":
        return f"{value:.1f} months"
    return f"{value:,.2f}"
