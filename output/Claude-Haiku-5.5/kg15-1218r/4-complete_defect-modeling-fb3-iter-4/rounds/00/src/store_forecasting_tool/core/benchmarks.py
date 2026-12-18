"""Industry benchmark values for critical restaurant operating metrics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkValue:
    """Industry benchmark with its acceptable range."""

    metric_name: str
    benchmark_value: float
    min_allowed: float
    max_allowed: float
    description: str = ""


INDUSTRY_BENCHMARKS: dict[str, BenchmarkValue] = {
    bench.metric_name: bench
    for bench in (
        BenchmarkValue("ingredient_cost_ratio", 0.32, 0.25, 0.38, "Ingredient cost / revenue"),
        BenchmarkValue("packaging_cost_ratio", 0.04, 0.02, 0.07, "Packaging cost / revenue"),
        BenchmarkValue("commission_rate", 0.15, 0.05, 0.25, "Platform commission / revenue"),
        BenchmarkValue("platform_fee_rate", 0.03, 0.00, 0.08, "Platform service fee / revenue"),
        BenchmarkValue("conversion_rate", 0.40, 0.15, 0.80, "Order conversion rate"),
        BenchmarkValue("rent_ratio", 0.08, 0.03, 0.15, "Rent / revenue"),
        BenchmarkValue("labor_ratio", 0.25, 0.15, 0.35, "Labor cost / revenue"),
        BenchmarkValue("marketing_ratio", 0.05, 0.00, 0.12, "Marketing cost / revenue"),
        BenchmarkValue("gross_profit_margin", 0.60, 0.45, 0.80, "Gross profit / revenue"),
    )
}


def is_within_benchmark(metric_name: str, value: float) -> bool:
    """Return True when the value lies within the allowed benchmark range."""
    bench = INDUSTRY_BENCHMARKS.get(metric_name)
    if bench is None:
        return True
    return bench.min_allowed <= value <= bench.max_allowed


def check_benchmark(metric_name: str, value: float) -> str | None:
    """Return a message when the value falls outside the benchmark range, else None."""
    bench = INDUSTRY_BENCHMARKS.get(metric_name)
    if bench is None:
        return None
    label = bench.description or metric_name
    if value < bench.min_allowed:
        return (
            f"{label} at {value:.1%} is below the industry range "
            f"{bench.min_allowed:.0%}-{bench.max_allowed:.0%} "
            f"(benchmark {bench.benchmark_value:.0%})."
        )
    if value > bench.max_allowed:
        return (
            f"{label} at {value:.1%} is above the industry range "
            f"{bench.min_allowed:.0%}-{bench.max_allowed:.0%} "
            f"(benchmark {bench.benchmark_value:.0%})."
        )
    return None
