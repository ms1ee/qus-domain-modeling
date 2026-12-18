"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP,
    SENSITIVITY_LABELS,
    perform_sensitivity_analysis,
)
from ..core.paths import EVALUATION_DIR as _EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.project_storage import safe_file_stem  # noqa: E402

EVALUATION_DIR: Path = _EVALUATION_DIR


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _pct(value: float) -> str:
    return f"{float(value):.2%}"


def _complete_results(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        sensitivity = perform_sensitivity_analysis(project, results)
        results["sensitivity_analysis"] = sensitivity["sensitivity_analysis"]
        results["suggestions"] = sensitivity["suggestions"]
    return results


def _draw_break_even_chart(project: Project, results: Mapping[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = results["break_even_scenarios"]
    volumes = [row["orderVolume"] for row in scenarios]
    revenues = [row["revenue"] for row in scenarios]
    costs = [row["totalCost"] for row in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenues, marker="o", label="Monthly revenue")
    ax.plot(volumes, costs, marker="s", label="Monthly total cost")

    break_even = float(results["break_even_order_volume"])
    if break_even < BREAK_EVEN_CAP:
        ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even ({break_even:.1f} orders/day)")
    forecast = float(results["predicted_daily_orders"])
    ax.axvline(forecast, color="green", linestyle=":", label=f"Forecast ({forecast:.1f} orders/day)")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def _build_markdown(project: Project, results: Mapping[str, Any], chart_name: str) -> List[str]:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}_")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Area / region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude:.5f}, {project.longitude:.5f} |")
    add(f"| Daily customer exposure | {project.daily_customers:,.0f} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for cat_name, ratio in project.categories.items():
        add(f"| {cat_name} | {_pct(ratio)} |")
    if not project.categories:
        add("| (none) | - |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.2f} | orders/day |")
    add(f"| Customer unit price (after subsidy) | {_money(results['customer_unit_price'])} | per order |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} | % of revenue |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} | per month |")
    add(f"| Net profit margin | {_pct(results['net_profit_margin'])} | % of revenue |")
    add(f"| Payback period | {results['payback_period_months']:.1f} | months |")
    add(f"| Payback note | {results.get('payback_note', '')} | - |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("### Fixed costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for key, label in (
        ("rent", "Rent"),
        ("labor", "Core labor"),
        ("marketing", "Marketing"),
        ("equipment_depreciation", "Equipment depreciation"),
        ("total", "Total fixed costs"),
    ):
        add(f"| {label} | {_money(results['fixed_costs'][key])} |")
    add("")
    add("### Variable costs (monthly)")
    add("")
    add("| Item | Amount |")
    add("| --- | --- |")
    for key, amount in results["variable_costs"].items():
        add(f"| {key.replace('_', ' ').capitalize()} | {_money(amount)} |")
    add("")
    add(f"- Contribution per order: {_money(results['contribution_per_order'])}")
    add(f"- Contribution margin ratio: {_pct(results['contribution_margin_ratio'])}")
    add(f"- Ingredient tier discount applied: {_pct(results['ingredient_discount'])}")
    add("")

    add("## 4. Contribution Margin by Category")
    add("")
    add("| Category | Monthly contribution |")
    add("| --- | --- |")
    for cat_name, amount in results["category_contribution"].items():
        add(f"| {cat_name} | {_money(amount)} |")
    if not results["category_contribution"]:
        add("| (none) | - |")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be = float(results["break_even_order_volume"])
    if be >= BREAK_EVEN_CAP:
        add("Break-even volume is not reachable (contribution per order is not positive).")
    else:
        add(f"Break-even volume: **{be:.2f} orders/day**.")
    add("")
    add("| Orders/day | Revenue | Total cost | Profit |")
    add("| --- | --- | --- | --- |")
    for row in results["break_even_scenarios"]:
        add(
            f"| {row['orderVolume']:.2f} | {_money(row['revenue'])} | "
            f"{_money(row['totalCost'])} | {_money(row['profit'])} |"
        )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the absolute change in monthly net profit when the factor rises by 10%.")
    add("")
    add("| Rank | Factor | Impact on monthly net profit |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        label = SENSITIVITY_LABELS.get(factor, factor)
        add(f"| {rank} | {label} | {_money(impact)} |")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    add("| Metric | Actual | Benchmark | Status | Source |")
    add("| --- | --- | --- | --- | --- |")
    for metric, entry in results["benchmark_comparison"].items():
        actual = entry["actual"]
        bench = entry["benchmark"]
        if metric == "payback_period_months":
            actual_text, bench_text = f"{actual:.1f}", f"{bench:.1f}"
        else:
            actual_text, bench_text = _pct(actual), _pct(bench)
        add(f"| {metric} | {actual_text} | {bench_text} | {entry['status']} | {entry['source']} |")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 9. Forecast Parameters and Volume Fluctuation")
    add("")
    params = results.get("forecast_parameters", {})
    add("| Parameter | Value |")
    add("| --- | --- |")
    add(f"| Platform subsidy rate | {_pct(params.get('platform_subsidy_rate', 0.05))} |")
    add(f"| Price elasticity coefficient | {params.get('price_elasticity_coefficient', 1.5):.2f} |")
    add(f"| Category influence factor | {params.get('category_influence_factor', 1.0):.2f} |")
    add("")
    period_orders = results.get("period_daily_orders", {})
    if period_orders:
        add("| Period type | Average daily orders |")
        add("| --- | --- |")
        for period, orders in period_orders.items():
            add(f"| {period} | {float(orders):.2f} |")
        add("")

    return lines


def generate_md_report(project: Project, analysis_results: Mapping[str, Any]) -> str:
    """Write a Markdown feasibility report and its break-even chart.

    ``analysis_results`` is the ``analyze_costs_and_profits`` output, optionally merged with
    the ``perform_sensitivity_analysis`` output. Returns the path of the written .md file.
    """
    results = _complete_results(project, analysis_results)
    chart_path = _draw_break_even_chart(project, results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{safe_file_stem(project.name)}_feasibility_report.md"
    lines = _build_markdown(project, results, chart_path.name)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
