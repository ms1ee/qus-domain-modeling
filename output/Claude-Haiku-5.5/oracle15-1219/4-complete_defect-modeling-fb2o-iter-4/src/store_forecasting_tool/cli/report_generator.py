"""Markdown feasibility report generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Mapping

from ..analysis.break_even import (
    build_break_even_scenarios,
    compute_break_even_point,
    render_break_even_chart,
)
from ..core.project_models import Project
from ..core.validation import BENCHMARKS, check_benchmarks, is_number

# <task root>/evaluation
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def benchmark_metrics(project: Project, analysis_results: Mapping) -> Dict[str, float]:
    """Metrics compared against industry benchmarks."""
    revenue = float(analysis_results.get("monthly_revenue", 0.0))
    metrics: Dict[str, float] = {
        "gross_profit_margin": float(analysis_results["gross_profit_margin"]),
        "payback_period_months": float(analysis_results["payback_period_months"]),
        "ingredient_cost_ratio": float(project.ingredient_cost_ratio),
    }
    if revenue > 0:
        metrics["rent_to_revenue_ratio"] = project.monthly_rent / revenue
        metrics["labor_to_revenue_ratio"] = project.monthly_labor_cost / revenue
    return metrics


def _fmt_number(value, digits: int = 2) -> str:
    if not is_number(value):
        return "Never" if isinstance(value, float) and math.isinf(value) else "N/A"
    return f"{float(value):,.{digits}f}"


def _fmt_payback(value) -> str:
    if isinstance(value, float) and math.isinf(value):
        return "Never (no positive cash flow)"
    return f"{float(value):.1f}"


def _verdict(results: Mapping) -> str:
    net = float(results["net_profit"])
    payback = results["payback_period_months"]
    if net > 0 and is_number(payback) and float(payback) <= 36:
        return "Feasible: positive net profit and payback within 36 months."
    if net > 0:
        return "Marginally feasible: profitable, but payback is slow or unknown."
    return "Not feasible under current assumptions: monthly net profit is not positive."


def _build_markdown(project: Project, results: Mapping, chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude:.5f}, {project.longitude:.5f} |")
    add("")
    add("**Category composition**")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily orders | {_fmt_number(results['predicted_daily_orders'])} | orders/day |")
    add(f"| Customer unit price | {_fmt_number(results['avg_item_price'])} | CNY |")
    add(f"| Gross profit margin | {_fmt_number(float(results['gross_profit_margin']) * 100)} | % |")
    add(f"| Net profit | {_fmt_number(results['net_profit'])} | CNY/month |")
    add(f"| Payback period | {_fmt_payback(results['payback_period_months'])} | months |")
    add(f"| Monthly revenue | {_fmt_number(results.get('monthly_revenue', 0.0))} | CNY/month |")
    add(f"| Monthly fixed costs (incl. depreciation) | "
        f"{_fmt_number(results.get('monthly_fixed_costs', 0.0))} | CNY/month |")
    add(f"| Contribution per order | {_fmt_number(results.get('contribution_per_order', 0.0))} | CNY |")
    add(f"| Break-even daily orders | {_fmt_number(results.get('break_even_daily_orders', float('inf')))} | orders/day |")
    add("")

    add("## 3. Benchmark Comparison")
    add("")
    add("| Metric | Value | Benchmark | Source |")
    add("| --- | --- | --- | --- |")
    metrics = benchmark_metrics(project, results)
    for key, value in metrics.items():
        bench = BENCHMARKS[key]
        shown = _fmt_payback(value) if key == "payback_period_months" else f"{value:.3f}"
        add(f"| {key} | {shown} | {bench.benchmark_value:.3f} | {bench.source} |")
    add("")
    for message in check_benchmarks(metrics):
        add(f"- {message}")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    break_even = compute_break_even_point(results)
    add(f"Break-even point: **{_fmt_number(break_even)} orders/day**")
    add("")
    add("| Scenario | Daily orders | Monthly net profit (CNY) |")
    add("| --- | --- | --- |")
    for scenario in build_break_even_scenarios(results):
        add(f"| {scenario['scenario']} | {scenario['daily_orders']:.2f} | "
            f"{scenario['monthly_profit']:,.2f} |")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    ranking = results.get("sensitivity_analysis")
    if ranking:
        add("| Rank | Parameter | Impact on monthly net profit (CNY, +/-10%) |")
        add("| --- | --- | --- |")
        for rank, (name, impact) in enumerate(ranking, start=1):
            add(f"| {rank} | {name} | {float(impact):,.2f} |")
    else:
        add("Sensitivity analysis was not performed.")
    add("")

    add("## 6. Suggestions")
    add("")
    suggestions = results.get("suggestions")
    if suggestions:
        for suggestion in suggestions:
            add(f"- {suggestion}")
    else:
        add("No suggestions available.")
    add("")

    add("## 7. Feasibility Conclusion")
    add("")
    add(_verdict(results))
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    analysis_results is the analyze_costs_and_profits dict, optionally merged
    with the perform_sensitivity_analysis keys. Returns the path of the written .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    render_break_even_chart(project, analysis_results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, analysis_results, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
