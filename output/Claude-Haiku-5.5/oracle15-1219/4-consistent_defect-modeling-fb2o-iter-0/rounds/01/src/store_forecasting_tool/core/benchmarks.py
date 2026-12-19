"""Industry benchmark values for critical metrics."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class BenchmarkValue:
    metric: str
    industry_value: float
    description: str


BENCHMARKS: tuple[BenchmarkValue, ...] = (
    BenchmarkValue("gross_profit_margin", 0.65, "Share of revenue left after ingredients and packaging"),
    BenchmarkValue("net_profit_margin", 0.10, "Share of revenue left after all costs"),
    BenchmarkValue("payback_period_months", 24.0, "Months needed to recover the initial investment"),
    BenchmarkValue("ingredient_cost_ratio", 0.32, "Ingredient cost as a share of item price"),
    BenchmarkValue("packaging_cost_ratio", 0.04, "Packaging cost as a share of item price"),
    BenchmarkValue("rent_to_revenue", 0.08, "Monthly rent as a share of monthly revenue"),
    BenchmarkValue("labor_to_revenue", 0.25, "Monthly labor cost as a share of monthly revenue"),
    BenchmarkValue("conversion_rate", 0.25, "In-store conversion rate of exposed customers"),
)

BENCHMARK_BY_METRIC: dict[str, BenchmarkValue] = {b.metric: b for b in BENCHMARKS}


def find_benchmark(metric: str) -> BenchmarkValue | None:
    return BENCHMARK_BY_METRIC.get(metric)


def get_benchmark(metric: str) -> float:
    return BENCHMARK_BY_METRIC[metric].industry_value


def compare_with_benchmark(metric: str, value: float, higher_is_better: bool = True) -> str:
    """Return a human-readable comparison of a value with its industry benchmark."""
    benchmark = find_benchmark(metric)
    if benchmark is None:
        return "No industry benchmark available."
    if higher_is_better:
        verdict = "meets or exceeds" if value >= benchmark.industry_value else "is below"
    else:
        verdict = "is within" if value <= benchmark.industry_value else "exceeds"
    return f"{metric} {value:.4g} {verdict} the industry benchmark {benchmark.industry_value:.4g}."
