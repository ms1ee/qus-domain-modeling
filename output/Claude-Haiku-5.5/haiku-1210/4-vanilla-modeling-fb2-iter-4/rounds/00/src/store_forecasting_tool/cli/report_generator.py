"""Markdown feasibility report with break-even, fluctuation and sensitivity charts."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.validation import compare_with_benchmarks  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report"]


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(value: float) -> str:
    return f"{value:.1f} months" if _finite(value) else "Never (no positive cash flow)"


def _break_even_text(value: float) -> str:
    return f"{value:,.1f}" if _finite(value) else "Not reachable (non-positive unit contribution)"


def _draw_break_even_chart(project, results: Dict[str, Any], path: Path) -> None:
    scenarios = results["break_even_scenarios"]
    volumes = [s["order_volume"] for s in scenarios]
    revenue = [s["total_revenue"] for s in scenarios]
    cost = [s["total_cost"] for s in scenarios]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue, marker="o", label="Total revenue (monthly)")
    ax.plot(volumes, cost, marker="s", label="Total cost (monthly)")
    ax.fill_between(volumes, cost, revenue, where=[r >= c for r, c in zip(revenue, cost)],
                    interpolate=True, color="green", alpha=0.2, label="Profit zone")
    ax.fill_between(volumes, cost, revenue, where=[r < c for r, c in zip(revenue, cost)],
                    interpolate=True, color="red", alpha=0.2, label="Loss zone")
    break_even = results["break_even_daily_orders"]
    if _finite(break_even):
        ax.axvline(break_even, linestyle="--", color="black",
                   label=f"Break-even ~ {break_even:,.0f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Amount per month (CNY)")
    ax.set_title(f"Break-even (cost-volume-profit) analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_fluctuation_chart(project, results: Dict[str, Any], path: Path) -> None:
    labels = results.get("weekly_labels") or ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    curve = results.get("weekly_fluctuation_curve") or []
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(labels[: len(curve)], curve, color="steelblue")
    ax.axhline(results["predicted_daily_orders"], color="orange", linestyle="--", label="Average daily orders")
    ax.set_ylabel("Orders per day")
    ax.set_title(f"Weekly order fluctuation: {project.name}")
    ax.legend()
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(project, results: Dict[str, Any], path: Path) -> None:
    ranking = list(results["sensitivity_analysis"])
    labels = [name for name, _ in ranking][::-1]
    values = [value for _, value in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh(labels, values, color="darkorange")
    ax.set_xlabel("Absolute change in monthly net profit (CNY) for a 10% shift")
    ax.set_title(f"Sensitivity ranking: {project.name}")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project, results: Dict[str, Any], charts: Dict[str, str]) -> str:
    lines = []
    add = lines.append
    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| Average item price (list) | {_money(project.avg_item_price)} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion | Influence factor |")
    add("| --- | --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.1%} | {project.get_influence_factor(name):.2f} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:,.1f} orders/day |")
    add(f"| Customer unit price (after subsidy) | {_money(results['customer_unit_price'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Net profit (monthly) | {_money(results['net_profit'])} |")
    add(f"| Net profit (annual) | {_money(results['annual_net_profit'])} |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Stage | Value |")
    add("| --- | --- |")
    add(f"| Exposure (location-adjusted passenger flow) | {results['exposure']:,.1f} |")
    add(f"| Location factor | {results['location_factor']:.2f} |")
    add(f"| Category match score | {results['category_match']:.3f} |")
    add(f"| In-store conversion rate | {_pct(results['in_store_conversion_rate'])} |")
    add(f"| Order conversion rate | {_pct(results['order_conversion_rate'])} |")
    add(f"| Subsidy demand multiplier | {results['subsidy_demand_multiplier']:.3f} |")
    add(f"| Platform subsidy rate / elasticity | {_pct(results['platform_subsidy_rate'])} / {results['price_elasticity']:.2f} |")
    add("")
    add("### Time-period fluctuation")
    add("")
    add("| Period | Coefficient | Orders per day |")
    add("| --- | --- | --- |")
    coefficients = results.get("time_period_coefficients", {})
    period_orders = results.get("time_period_orders", {})
    for period in ("weekday", "weekend", "holiday"):
        if period in coefficients:
            add(f"| {period.capitalize()} | {coefficients[period]:.3f} | {period_orders.get(period, 0.0):,.1f} |")
    add("")
    add(f"![Weekly order fluctuation]({charts['fluctuation']})")
    add("")

    add("## 4. Cost Structure (monthly)")
    add("")
    revenue = results["monthly_revenue"]
    add("| Cost item | Type | Amount | Share of revenue |")
    add("| --- | --- | --- | --- |")
    cost_types = {
        "ingredient": "Variable", "packaging": "Variable", "commission": "Variable",
        "platform_fee": "Variable", "rent": "Fixed", "labor": "Fixed",
        "marketing": "Fixed", "depreciation": "Fixed",
    }
    for item, amount in results["cost_breakdown"].items():
        share = amount / revenue if revenue > 0 else 0.0
        add(f"| {item.replace('_', ' ').capitalize()} | {cost_types.get(item, '')} | {_money(amount)} | {_pct(share)} |")
    add(f"| **Monthly revenue** | | {_money(revenue)} | 100.00% |")
    add(f"| **Total variable cost** | Variable | {_money(results['total_variable_cost'])} | |")
    add(f"| **Total fixed cost** | Fixed | {_money(results['total_fixed_cost'])} | |")
    add("")
    if results.get("applied_tiers"):
        add("Applied tiered cost rules:")
        add("")
        for tier in results["applied_tiers"]:
            add(f"- {tier}")
        add("")

    add("## 5. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    add("| Metric | Value |")
    add("| --- | --- |")
    add(f"| Unit contribution | {_money(results['unit_contribution'])} |")
    add(f"| Contribution margin ratio | {_pct(results['contribution_margin_ratio'])} |")
    add(f"| Break-even orders (monthly) | {_break_even_text(results['break_even_monthly_orders'])} |")
    add(f"| Break-even orders (daily) | {_break_even_text(results['break_even_daily_orders'])} |")
    add(f"| Break-even revenue (monthly) | {_money(results['break_even_revenue']) if _finite(results['break_even_revenue']) else 'Not reachable'} |")
    add("")
    add(f"![Break-even chart]({charts['break_even']})")
    add("")
    add("### Scenario table")
    add("")
    add("| Daily orders | Monthly revenue | Monthly cost | Monthly profit |")
    add("| --- | --- | --- | --- |")
    for scenario in results["break_even_scenarios"]:
        add(
            f"| {scenario['order_volume']} | {_money(scenario['total_revenue'])} | "
            f"{_money(scenario['total_cost'])} | {_money(scenario['profit'])} |"
        )
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the absolute change in monthly net profit when each driver moves by 10%.")
    add("")
    add("| Rank | Factor | Impact (CNY/month) |")
    add("| --- | --- | --- |")
    ranking = list(results["sensitivity_analysis"])
    for rank, (name, value) in enumerate(ranking, start=1):
        add(f"| {rank} | {name} | {_money(value)} |")
    add("")
    add("Key factors affecting profitability:")
    add("")
    for name, value in ranking[:3]:
        add(f"- **{name}**: {_money(value)} CNY/month impact for a 10% change")
    add("")
    add(f"![Sensitivity ranking]({charts['sensitivity']})")
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    benchmark_lines = compare_with_benchmarks(project)
    if benchmark_lines:
        for line in benchmark_lines:
            add(f"- {line}")
    else:
        add("- No benchmarked parameters available.")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the Markdown feasibility report and its charts; returns the .md file path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_names = {
        "break_even": f"{project.name}_break_even_chart.png",
        "fluctuation": f"{project.name}_fluctuation_chart.png",
        "sensitivity": f"{project.name}_sensitivity_chart.png",
    }
    _draw_break_even_chart(project, results, EVALUATION_DIR / chart_names["break_even"])
    _draw_fluctuation_chart(project, results, EVALUATION_DIR / chart_names["fluctuation"])
    _draw_sensitivity_chart(project, results, EVALUATION_DIR / chart_names["sensitivity"])

    markdown = _build_markdown(project, results, chart_names)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write(markdown)
    return str(md_path)
