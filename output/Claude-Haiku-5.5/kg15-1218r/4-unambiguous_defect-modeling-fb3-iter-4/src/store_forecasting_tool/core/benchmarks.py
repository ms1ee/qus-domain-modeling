"""Indicative industry benchmark values for chain restaurant stores."""
from dataclasses import dataclass
from typing import Dict

_SOURCE = "Indicative industry benchmark for chain restaurants (planning guideline)"


@dataclass(frozen=True)
class BenchmarkValue:
    """A single benchmark metric."""

    metric_name: str
    value: float
    source: str


BENCHMARKS: Dict[str, BenchmarkValue] = {
    b.metric_name: b
    for b in (
        # Minimum acceptable gross profit margin, in percent.
        BenchmarkValue("gross_profit_margin", 60.0, _SOURCE),
        # Maximum acceptable payback period, in months.
        BenchmarkValue("payback_period_months", 24.0, _SOURCE),
        # Maximum labour cost as percent of revenue.
        BenchmarkValue("labor_cost_ratio", 25.0, _SOURCE),
        # Maximum rent as percent of revenue.
        BenchmarkValue("rent_cost_ratio", 10.0, _SOURCE),
        # Maximum promotional spend as percent of revenue.
        BenchmarkValue("marketing_cost_ratio", 5.0, _SOURCE),
        # Minimum in-store conversion rate (fraction).
        BenchmarkValue("conversion_rate", 0.5, _SOURCE),
        # Maximum ingredient cost ratio (fraction of item price).
        BenchmarkValue("ingredient_cost_ratio", 0.35, _SOURCE),
        # Maximum packaging cost ratio (fraction of item price).
        BenchmarkValue("packaging_cost_ratio", 0.03, _SOURCE),
        # Maximum break-even volume as a fraction of forecast volume.
        BenchmarkValue("break_even_utilisation", 0.8, _SOURCE),
    )
}


def get_benchmark(metric_name: str) -> BenchmarkValue:
    """Return the benchmark for a metric name."""
    return BENCHMARKS[metric_name]
