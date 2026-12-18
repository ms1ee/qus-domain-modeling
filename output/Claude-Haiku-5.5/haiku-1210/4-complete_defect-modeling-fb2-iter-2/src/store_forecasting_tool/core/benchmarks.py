"""Industry benchmark values used for comparison and recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .project_models import Project


@dataclass
class BenchmarkValue:
    metric_name: str
    industry_value: float
    source: str


_SOURCE = "Indicative chain catering industry reference value"

BENCHMARKS: Dict[str, BenchmarkValue] = {
    "ingredient_cost_ratio": BenchmarkValue("ingredient_cost_ratio", 0.30, _SOURCE),
    "packaging_cost_ratio": BenchmarkValue("packaging_cost_ratio", 0.04, _SOURCE),
    "commission_rate": BenchmarkValue("commission_rate", 0.18, _SOURCE),
    "gross_profit_margin": BenchmarkValue("gross_profit_margin", 0.62, _SOURCE),
    "labor_cost_ratio": BenchmarkValue("labor_cost_ratio", 0.25, _SOURCE),
    "rent_ratio": BenchmarkValue("rent_ratio", 0.10, _SOURCE),
    "payback_period_months": BenchmarkValue("payback_period_months", 24.0, _SOURCE),
}


def get_benchmark(metric_name: str) -> BenchmarkValue:
    return BENCHMARKS[metric_name]


def _format_value(name: str, value: float) -> str:
    if name.endswith("months"):
        return f"{value:.1f} months"
    return f"{value * 100:.2f}%"


def compare_with_benchmarks(
    project: Project, analysis_results: Optional[Dict[str, Any]] = None
) -> List[str]:
    """Compare project metrics with benchmark values and return readable lines."""
    lines: List[str] = []
    checks = [
        ("ingredient_cost_ratio", project.ingredient_cost_ratio, False),
        ("packaging_cost_ratio", project.packaging_cost_ratio, False),
        ("commission_rate", project.commission_rate, False),
    ]

    if analysis_results:
        gross = float(analysis_results.get("gross_profit_margin", 0.0))
        checks.append(("gross_profit_margin", gross, True))
        revenue = float(analysis_results.get("monthly_revenue", 0.0))
        if revenue > 0:
            checks.append(("labor_cost_ratio", project.monthly_labor_cost / revenue, False))
            checks.append(("rent_ratio", project.monthly_rent / revenue, False))

    for name, actual, higher_is_better in checks:
        bench = BENCHMARKS[name].industry_value
        if higher_is_better:
            status = "meets benchmark" if actual >= bench else "below benchmark"
        else:
            status = "within benchmark" if actual <= bench else "above benchmark"
        lines.append(
            f"{name}: {_format_value(name, actual)} vs benchmark "
            f"{_format_value(name, bench)} -> {status}"
        )

    if analysis_results is not None and "payback_period_months" in analysis_results:
        payback = float(analysis_results["payback_period_months"])
        bench = BENCHMARKS["payback_period_months"].industry_value
        if payback < 0:
            lines.append("payback_period_months: not paid back -> above benchmark")
        else:
            status = "within benchmark" if payback <= bench else "above benchmark"
            lines.append(
                f"payback_period_months: {_format_value('payback_period_months', payback)} "
                f"vs benchmark {_format_value('payback_period_months', bench)} -> {status}"
            )
    return lines
