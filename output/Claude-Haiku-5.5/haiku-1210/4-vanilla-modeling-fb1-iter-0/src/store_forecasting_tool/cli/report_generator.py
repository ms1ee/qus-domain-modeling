"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    NEVER_PAYS_BACK_MONTHS,
    calculate_break_even,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYS_BACK_MONTHS:
        return "Not reached (the store does not pay back)"
    return f"{months:.1f} months"


def _plot_break_even_chart(project_name: str, be: dict, path: Path) -> None:
    scenarios = be["scenarios"]
    xs = [s["daily_orders"] for s in scenarios]
    revenue = [s["revenue"] for s in scenarios]
    total_cost = [s["total_cost"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Daily revenue", color="tab:green", linewidth=2)
    ax.plot(xs, total_cost, label="Daily total cost", color="tab:red", linewidth=2)

    be_daily = be["break_even_daily_orders"]
    if math.isfinite(be_daily):
        ax.axvline(be_daily, color="gray", linestyle="--", label=f"Break-even: {be_daily:.1f} orders/day")
        ax.scatter([be_daily], [be_daily * be["unit_price"]], color="black", zorder=5)
    ax.axvline(be["current_daily_orders"], color="tab:blue", linestyle=":",
               label=f"Forecast: {be['current_daily_orders']:.1f} orders/day")

    ax.set_title(f"{project_name} - Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity_chart(project_name: str, sensitivity: list, path: Path) -> None:
    labels = [name for name, _ in sensitivity][::-1]
    values = [value for _, value in sensitivity][::-1]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:orange")
    ax.set_title(f"{project_name} - Sensitivity Ranking (impact on monthly net profit)")
    ax.set_xlabel("Average absolute change in monthly net profit for a 10% factor change (CNY)")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: dict, be: dict, sensitivity: list,
                    suggestions: list, chart_name: str, sensitivity_chart_name: str) -> str:
    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    lines.append(f"| Platform subsidy rate | {project.platform_subsidy_rate:.1%} |")
    lines.append(f"| Price elasticity coefficient | {project.price_elasticity_coefficient:.2f} |")
    lines.append(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    lines.append("")
    lines.append("### Category structure")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("| --- | --- |")
    for cat_name, ratio in project.categories.items():
        lines.append(f"| {cat_name} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value | Unit |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Average daily order volume | {results['predicted_daily_orders']:.1f} | orders/day |")
    lines.append(f"| Customer unit price | {results['avg_item_price']:.2f} | CNY |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.1%} | % |")
    lines.append(f"| Net profit | {results['net_profit']:,.2f} | CNY/month |")
    lines.append(f"| Payback period | {_payback_text(results['payback_period_months'])} | months |")
    lines.append(f"| Monthly revenue | {results['monthly_revenue']:,.2f} | CNY/month |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Behavior | Monthly amount (CNY) |")
    lines.append("| --- | --- | --- |")
    for item in results["cost_items"]:
        lines.append(f"| {item['name']} | {item['behavior']} | {item['monthly_amount']:,.2f} |")
    lines.append("")
    lines.append("### Unit contribution by category")
    lines.append("")
    lines.append("| Category | Unit contribution (CNY) |")
    lines.append("| --- | --- |")
    for cat_name, value in results.get("category_contributions", {}).items():
        lines.append(f"| {cat_name} | {value:.2f} |")
    lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    be_daily = be["break_even_daily_orders"]
    be_daily_text = f"{be_daily:.1f} orders/day" if math.isfinite(be_daily) else "not reachable (non-positive unit contribution)"
    lines.append(f"- Break-even volume: {be_daily_text}")
    if math.isfinite(be["break_even_daily_revenue"]):
        lines.append(f"- Break-even daily revenue: CNY {be['break_even_daily_revenue']:,.2f}")
    lines.append(f"- Margin of safety: {be['margin_of_safety']:.1%}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append("Factors ranked by their impact on monthly net profit (a 10% change in each factor).")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit (CNY) |")
    lines.append("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {name} | {impact:,.2f} |")
    lines.append("")
    lines.append("Key profitability factors (top 3):")
    lines.append("")
    for name, impact in sensitivity[:3]:
        lines.append(f"- {name}: CNY {impact:,.2f} per month per 10% change")
    lines.append("")
    lines.append(f"![Sensitivity chart]({sensitivity_chart_name})")
    lines.append("")

    lines.append("## 6. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(suggestions, start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate a Markdown feasibility report and its charts.

    analysis_results is the analyze_costs_and_profits dict, optionally merged with
    the perform_sensitivity_analysis keys. The break-even chart is written to
    EVALUATION_DIR / f"{project.name}_break_even_chart.png".

    Returns the path of the written .md file as a string.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    be = calculate_break_even(project, results)

    chart_name = f"{project.name}_break_even_chart.png"
    sensitivity_chart_name = f"{project.name}_sensitivity_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    sensitivity_chart_path = EVALUATION_DIR / sensitivity_chart_name

    _plot_break_even_chart(project.name, be, chart_path)
    _plot_sensitivity_chart(project.name, results["sensitivity_analysis"], sensitivity_chart_path)

    content = _build_markdown(
        project,
        results,
        be,
        results["sensitivity_analysis"],
        results["suggestions"],
        chart_name,
        sensitivity_chart_name,
    )

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
