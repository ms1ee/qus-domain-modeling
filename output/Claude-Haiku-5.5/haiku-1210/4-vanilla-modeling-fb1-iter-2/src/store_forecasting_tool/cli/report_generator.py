"""Markdown feasibility report with break-even, cost and sensitivity charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_DAILY_ORDERS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _plot_break_even(results: Dict[str, Any], path: Path) -> None:
    scenarios = results["break_even_scenarios"]
    volumes = [item["order_volume"] for item in scenarios]
    revenue = [item["revenue"] for item in scenarios]
    total_cost = [item["total_cost"] for item in scenarios]
    profit = [item["profit"] for item in scenarios]

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(volumes, revenue, color="#2a9d8f", linewidth=2, label="Revenue")
    ax.plot(volumes, total_cost, color="#e76f51", linewidth=2, label="Total cost")
    ax.plot(volumes, profit, color="#264653", linewidth=2, linestyle="--", label="Net profit")
    ax.axhline(0, color="black", linewidth=0.8)

    break_even = float(results["break_even_daily_orders"])
    if break_even < UNREACHABLE_DAILY_ORDERS:
        ax.axvline(break_even, color="#6c757d", linestyle=":", label=f"Break-even: {break_even:.1f} orders/day")
    forecast = float(results["predicted_daily_orders"])
    ax.axvline(forecast, color="#f4a261", linestyle="-.", label=f"Forecast: {forecast:.1f} orders/day")

    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_cost_structure(results: Dict[str, Any], path: Path) -> None:
    components = results["monthly_cost_components"]
    labels = [key.replace("_", " ").capitalize() for key in components]
    values = [components[key] for key in components]

    fig, ax = plt.subplots(figsize=(9, 5))
    bars = ax.barh(labels, values, color="#457b9d")
    ax.bar_label(bars, fmt="%.0f", padding=3)
    ax.set_title("Monthly Cost Structure")
    ax.set_xlabel("Monthly amount")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(ranking: List, path: Path) -> None:
    labels = [item[0] for item in ranking][::-1]
    values = [float(item[1]) for item in ranking][::-1]

    fig, ax = plt.subplots(figsize=(9, 6))
    bars = ax.barh(labels, values, color="#e9c46a")
    ax.bar_label(bars, fmt="%.0f", padding=3)
    ax.set_title("Sensitivity of Monthly Net Profit (+/-10% change)")
    ax.set_xlabel("Impact on monthly net profit")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _payback_text(payback: float) -> str:
    if payback >= NEVER_PAYBACK_MONTHS:
        return f"Not reached (>= {NEVER_PAYBACK_MONTHS:.0f} months)"
    return f"{payback:.1f} months"


def _build_markdown(project: Project, results: Dict[str, Any], images: Dict[str, str]) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*")
    add("")

    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Latitude / Longitude | {project.latitude:.5f} / {project.longitude:.5f} |")
    add("")
    add("Category composition:")
    add("")
    for name, ratio in project.categories.items():
        add(f"- {name}: {ratio:.1%}")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value | Unit |")
    add("| --- | --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.1f} | orders/day |")
    add(f"| Customer unit price (after subsidy) | {results['avg_item_price']:.2f} | currency/order |")
    add(f"| Gross profit margin | {results['gross_profit_margin']:.1%} | % of revenue |")
    add(f"| Net profit | {results['net_profit']:,.2f} | currency/month |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} | months |")
    add("")

    revenue = results["monthly_revenue"]
    add("## 3. Cost Structure")
    add("")
    add("| Cost item | Monthly amount | Share of revenue |")
    add("| --- | --- | --- |")
    for key, value in results["monthly_cost_components"].items():
        share = value / revenue if revenue > 0 else 0.0
        add(f"| {key.replace('_', ' ').capitalize()} | {value:,.2f} | {share:.1%} |")
    add("")
    add(f"![Monthly cost structure]({images['cost']})")
    add("")
    add(f"Contribution per order: {results['contribution_per_order']:.2f} "
        f"({results['contribution_margin_rate']:.1%} of unit price).")
    add("")

    add("## 4. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    break_even = results["break_even_daily_orders"]
    if break_even >= UNREACHABLE_DAILY_ORDERS:
        add("Break-even is not reachable because the contribution per order is not positive.")
    else:
        add(f"- Break-even volume: {break_even:.1f} orders/day")
        add(f"- Break-even monthly revenue: {results['break_even_monthly_revenue']:,.2f}")
    add(f"- Monthly fixed cost: {results['monthly_fixed_cost']:,.2f}")
    add("")
    add(f"![Break-even analysis]({images['break_even']})")
    add("")
    add("| Order volume (orders/day) | Revenue | Total cost | Profit |")
    add("| --- | --- | --- | --- |")
    for scenario in results["break_even_scenarios"][::3]:
        add(
            f"| {scenario['order_volume']:.1f} | {scenario['revenue']:,.2f} | "
            f"{scenario['total_cost']:,.2f} | {scenario['profit']:,.2f} |"
        )
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Impact is the average absolute change in monthly net profit for a +/-10% change in each driver.")
    add("")
    add("| Rank | Factor | Impact on monthly net profit |")
    add("| --- | --- | --- |")
    ranking = results["sensitivity_analysis"]
    for rank, (label, impact) in enumerate(ranking, start=1):
        add(f"| {rank} | {label} | {impact:,.2f} |")
    add("")
    top_factors = ", ".join(label for label, _ in ranking[:3])
    add(f"Key profitability factors: {top_factors}.")
    add("")
    add(f"![Sensitivity ranking]({images['sensitivity']})")
    add("")

    add("## 6. Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 7. Assumptions")
    add("")
    add(f"- Platform subsidy rate: {project.forecast_model.platform_subsidy_rate:.1%}")
    add(f"- Price elasticity coefficient: {project.forecast_model.price_elasticity_coefficient:.2f}")
    add(f"- Category influence factor: {project.forecast_model.category_influence_factor:.2f}")
    add("- Costs are monthly; equipment depreciation spreads the initial investment over 36 months.")
    add("- Payback period = initial investment / monthly net profit.")
    add("")
    return "\n".join(lines) + "\n"


def generate_md_report(project: Project, analysis_results: Dict) -> str:
    """Write the Markdown feasibility report and its charts; return the report path."""
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    break_even_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    cost_path = EVALUATION_DIR / f"{project.name}_cost_structure_chart.png"
    sensitivity_path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _plot_break_even(results, break_even_path)
    _plot_cost_structure(results, cost_path)
    _plot_sensitivity(results["sensitivity_analysis"], sensitivity_path)

    images = {
        "break_even": break_even_path.name,
        "cost": cost_path.name,
        "sensitivity": sensitivity_path.name,
    }
    markdown = _build_markdown(project, results, images)
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
