"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import monthly_cost_breakdown, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# src/store_forecasting_tool/cli/report_generator.py -> parents[3] is the task root
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(value: float) -> str:
    if math.isinf(value):
        return "Never pays back (no positive net profit)"
    return f"{value:.1f} months"


def _orders_text(value: float) -> str:
    if math.isinf(value):
        return "Not reachable within search range"
    return f"{value:.1f}"


def _render_break_even_chart(project: Project, results: Dict[str, Any], chart_path: Path) -> None:
    price = float(results["avg_item_price"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)

    steps = 100
    xs = [upper * i / steps for i in range(steps + 1)]
    revenues: List[float] = []
    costs: List[float] = []
    for x in xs:
        breakdown = monthly_cost_breakdown(project, x, price)
        revenues.append(breakdown["revenue"])
        costs.append(breakdown["total_cost"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenues, label="Monthly revenue", color="#1f77b4")
    ax.plot(xs, costs, label="Monthly total cost", color="#ff7f0e")
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    operating_revenue = monthly_cost_breakdown(project, predicted, price)["revenue"]
    ax.scatter([predicted], [operating_revenue], color="green", zorder=5,
               label=f"Forecast: {predicted:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the break-even chart and a Markdown feasibility report.

    The analysis_results may already include the perform_sensitivity_analysis
    keys; if not, they are computed here. Returns the path of the written .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _render_break_even_chart(project, results, chart_path)

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated on {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Ratio |")
    lines.append("| --- | --- |")
    for cat_name, ratio in (project.categories or {}).items():
        lines.append(f"| {cat_name} | {_pct(float(ratio))} |")
    lines.append("")

    lines.append("## 2. Key Input Parameters")
    lines.append("")
    lines.append("| Parameter | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average item price (list) | {_money(project.avg_item_price)} |")
    lines.append(f"| Daily passenger flow | {project.daily_customers:,.0f} |")
    lines.append(f"| In-store conversion rate | {_pct(project.conversion_rate)} |")
    lines.append(f"| Platform subsidy rate | {_pct(project.platform_subsidy_rate)} |")
    lines.append(f"| Price elasticity coefficient | {project.price_elasticity:.2f} |")
    lines.append(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    lines.append(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    lines.append(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    lines.append(f"| Monthly net profit | {_money(results['net_profit'])} |")
    lines.append(f"| Annual net profit | {_money(results['annual_net_profit'])} |")
    lines.append(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    lines.append(f"| Contribution per order | {_money(results['contribution_per_order'])} |")
    lines.append(f"| Break-even daily orders | {_orders_text(results['break_even_daily_orders'])} |")
    lines.append(f"| Margin of safety | {_pct(results['margin_of_safety_rate'])} |")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    for item, amount in results["cost_breakdown"]["fixed"].items():
        lines.append(f"| {item.replace('_', ' ').capitalize()} | Fixed | {_money(amount)} |")
    for item, amount in results["cost_breakdown"]["variable"].items():
        lines.append(f"| {item.replace('_', ' ').capitalize()} | Variable | {_money(amount)} |")
    lines.append(f"| **Total fixed costs** | Fixed | {_money(results['monthly_fixed_costs'])} |")
    lines.append(f"| **Total variable costs** | Variable | {_money(results['monthly_variable_costs'])} |")
    lines.append("")

    if results.get("category_contribution"):
        lines.append("### Category unit contribution")
        lines.append("")
        lines.append("| Category | Unit contribution |")
        lines.append("| --- | --- |")
        for cat_name, value in results["category_contribution"].items():
            lines.append(f"| {cat_name} | {_money(value)} |")
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines.append(f"The store breaks even at {_orders_text(results['break_even_daily_orders'])} "
                 "orders per day under the current assumptions.")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Net profit change when each factor rises by 10%:")
    lines.append("")
    lines.append("| Rank | Factor | Net profit change (CNY/month) |")
    lines.append("| --- | --- | --- |")
    sensitivity = results.get("sensitivity_analysis", [])
    for rank, (factor, value) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {value:+,.2f} |")
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability")
    lines.append("")
    for factor, value in sensitivity[:3]:
        direction = "increases" if value > 0 else "decreases"
        lines.append(f"- **{factor}**: a 10% rise {direction} monthly net profit by {abs(value):,.2f} CNY.")
    lines.append("")

    lines.append("## 8. Optimisation Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
