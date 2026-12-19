"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (NEVER_PAYBACK_MONTHS,  # noqa: E402
                                      UNREACHABLE_BREAK_EVEN_ORDERS)

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not paid back within model horizon"
    return f"{months:.1f} months"


def generate_break_even_chart(project, analysis_results: dict) -> Path:
    """Draw revenue, cost and profit against daily orders; save as PNG."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    scenarios = analysis_results.get("break_even_scenarios", [])
    xs = [s["daily_orders"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, [s["monthly_revenue"] for s in scenarios], label="Monthly revenue")
    ax.plot(xs, [s["monthly_total_cost"] for s in scenarios], label="Monthly total cost")
    ax.plot(xs, [s["monthly_profit"] for s in scenarios], linestyle="--",
            label="Monthly net profit")
    ax.axhline(0, color="grey", linewidth=0.8)

    break_even = analysis_results.get("break_even_daily_orders", UNREACHABLE_BREAK_EVEN_ORDERS)
    if xs and break_even < UNREACHABLE_BREAK_EVEN_ORDERS and break_even <= max(xs):
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even ~ {break_even:.0f} orders/day")
    predicted = analysis_results.get("predicted_daily_orders")
    if predicted is not None:
        ax.axvline(predicted, color="green", linestyle="-.",
                   label=f"Forecast ~ {predicted:.0f} orders/day")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project, analysis: dict, chart_name: str) -> str:
    lines = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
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
    add(f"| Coordinates (lat, lon) | {project.latitude:.5f}, {project.longitude:.5f} |")
    add(f"| Average item price (list) | {project.avg_item_price:.2f} |")
    add(f"| Initial investment | {project.initial_investment:,.2f} |")
    add("")
    add("### Category composition")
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
    add(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} | orders/day |")
    add(f"| Customer unit price | {analysis['avg_item_price']:.2f} | currency/order |")
    add(f"| Gross profit margin | {analysis['gross_profit_margin']:.1%} | % of revenue |")
    add(f"| Net profit | {analysis['net_profit']:,.2f} | currency/month |")
    add(f"| Payback period | {_payback_text(analysis['payback_period_months'])} | months |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("### Conversion chain")
    add("")
    add("| Stage | Rate / multiplier | Basis |")
    add("| --- | --- | --- |")
    for stage in analysis.get("conversion_stages", []):
        add(f"| {stage['stage_name']} | {stage['conversion_rate']:.4f} | {stage['basis_factor']} |")
    add("")
    add(f"- Exposure customers: {analysis.get('exposure_customers', 0.0):.1f} per day")
    add(f"- Platform subsidy rate: {analysis.get('subsidy_rate', 0.0):.1%}; "
        f"price elasticity: {analysis.get('price_elasticity', 0.0):.2f}")
    add(f"- Category influence factor: {analysis.get('category_influence', 1.0):.2f}")
    add("")
    curves = analysis.get("volume_curves")
    if curves:
        add("### Volume fluctuation curves (orders/day)")
        add("")
        add("| Period | Data points | Decomposition |")
        add("| --- | --- | --- |")
        method = analysis.get("decomposition_method", "STL-style")
        for period in ("weekday", "weekend", "holiday"):
            points = ", ".join(f"{v:.1f}" for v in curves.get(period, []))
            add(f"| {period} | {points} | {method} |")
        add("")

    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Monthly amount | Behaviour | Type |")
    add("| --- | --- | --- | --- |")
    for item in analysis.get("cost_items", []):
        add(f"| {item['name']} | {item['amount']:,.2f} | {item['cost_behavior']} | {item['cost_type']} |")
    add("")
    add(f"- Monthly revenue: {analysis.get('monthly_revenue', 0.0):,.2f}")
    add(f"- Monthly variable costs: {analysis.get('monthly_variable_costs', 0.0):,.2f}")
    add(f"- Monthly fixed costs (incl. depreciation): {analysis.get('monthly_fixed_costs', 0.0):,.2f}")
    add(f"- Contribution per order: {analysis.get('contribution_per_order', 0.0):.2f} "
        f"({analysis.get('contribution_margin_rate', 0.0):.1%} of unit price)")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    break_even = analysis.get("break_even_daily_orders", UNREACHABLE_BREAK_EVEN_ORDERS)
    if break_even >= UNREACHABLE_BREAK_EVEN_ORDERS:
        add("- Break-even volume: not reachable with current contribution margin.")
    else:
        add(f"- Break-even volume: {break_even:.1f} orders/day")
    add("")
    add(f"![Break-even chart]({quote(chart_name)})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    sensitivity = analysis.get("sensitivity_analysis")
    if sensitivity:
        add("Impact = change in monthly net profit for a +10% change in the factor.")
        add("")
        add("| Rank | Factor | Impact on net profit | Direction |")
        add("| --- | --- | --- | --- |")
        for rank, (name, value) in enumerate(sensitivity, start=1):
            direction = "favourable" if value > 0 else ("unfavourable" if value < 0 else "neutral")
            add(f"| {rank} | {name} | {value:+.2f}% | {direction} |")
        add("")
        add("### Key factors affecting profitability")
        add("")
        for name, value in sensitivity[:3]:
            add(f"- {name} ({value:+.2f}% net profit per +10%)")
    else:
        add("_Sensitivity analysis not available._")
    add("")

    add("## 7. Improvement Suggestions")
    add("")
    suggestions = analysis.get("suggestions")
    if suggestions:
        for index, text in enumerate(suggestions, start=1):
            add(f"{index}. {text}")
    else:
        add("_No suggestions available._")
    add("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results: dict) -> str:
    """Write the feasibility report as Markdown and return the written file path."""
    chart_path = generate_break_even_chart(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, analysis_results, chart_path.name)
    with open(md_path, "w", encoding="utf-8") as handle:
        handle.write(content)
    return str(md_path)
