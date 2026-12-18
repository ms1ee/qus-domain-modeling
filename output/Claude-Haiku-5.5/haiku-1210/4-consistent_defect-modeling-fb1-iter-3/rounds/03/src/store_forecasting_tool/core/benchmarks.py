"""Industry benchmark values for critical metrics and comparison helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass(frozen=True)
class BenchmarkValue:
    """A benchmark threshold for one metric."""

    metric_name: str
    value: float
    higher_is_better: bool
    description: str


INDUSTRY_BENCHMARKS = (
    BenchmarkValue("gross_profit_margin", 0.60, True,
                   "Revenue minus ingredient and packaging cost, as share of revenue"),
    BenchmarkValue("net_profit_margin", 0.10, True,
                   "Monthly net profit as share of monthly revenue"),
    BenchmarkValue("payback_period_months", 18.0, False,
                   "Months to recover the initial investment"),
    BenchmarkValue("in_store_conversion_rate", 0.25, True,
                   "Share of exposed customers converting to in-store visits"),
    BenchmarkValue("rent_to_revenue", 0.10, False,
                   "Monthly rent as share of monthly revenue"),
    BenchmarkValue("labor_to_revenue", 0.25, False,
                   "Monthly core labor cost as share of monthly revenue"),
)


def compare_with_benchmarks(analysis_results: Dict[str, Any],
                            prediction_results: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Compare analysis metrics with industry benchmarks.

    Returns a list of rows: metric, actual, benchmark, status.
    """
    metrics = {
        "gross_profit_margin": analysis_results["gross_profit_margin"],
        "net_profit_margin": analysis_results["net_profit_margin"],
        "payback_period_months": analysis_results["payback_period_months"],
        "in_store_conversion_rate": prediction_results["in_store_conversion_rate"],
        "rent_to_revenue": analysis_results["rent_to_revenue"],
        "labor_to_revenue": analysis_results["labor_to_revenue"],
    }
    rows: List[Dict[str, Any]] = []
    for benchmark in INDUSTRY_BENCHMARKS:
        actual = float(metrics[benchmark.metric_name])
        if benchmark.higher_is_better:
            meets = actual >= benchmark.value
        else:
            meets = actual <= benchmark.value
        rows.append({
            "metric": benchmark.metric_name,
            "actual": actual,
            "benchmark": benchmark.value,
            "status": "meets benchmark" if meets else "misses benchmark",
            "description": benchmark.description,
        })
    return rows
