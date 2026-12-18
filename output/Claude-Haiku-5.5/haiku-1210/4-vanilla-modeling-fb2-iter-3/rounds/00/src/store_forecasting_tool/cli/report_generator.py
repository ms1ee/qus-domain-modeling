"""Markdown feasibility report and break-even / sensitivity chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if math.isfinite(value):
        return f"{value:.1f} months"
    return "Never pays back"


def _break_even_text(value: float) -> str:
    if math.isfinite(value):
        return f"{value:.1f} orders/day"
    return "Not reachable (contribution <= 0)"


def _draw_break_even_chart(analysis: Dict[str, Any], path: Path) -> None:
    price = float(analysis["avg_item_price"])
    orders = float(analysis["predicted_daily_orders"])
    fixed = float(analysis["monthly_fixed_cost"])
    var_per_order = float(analysis["variable_cost_per_order"])
    be = float(analysis["break_even_daily_orders"])

    x_max = max(orders * 2.0, 10.0)
    if math.isfinite(be):
        x_max = max(x_max, be * 1.5)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [price * DAYS_PER_MONTH * x for x in xs]
    total_cost = [fixed + var_per_order * DAYS_PER_MONTH * x for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="#2a9d8f")
    ax.plot(xs, total_cost, label="Monthly total cost", color="#e76f51")
    ax.axvline(orders, linestyle="--", color="gray", label=f"Forecast ({orders:.1f}/day)")
    if math.isfinite(be):
        ax.scatter(
            [be],
            [price * DAYS_PER_MONTH * be],
            color="black",
            zorder=5,
            label=f"Break-even ({be:.1f}/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(ranking: List[Any], path: Path) -> None:
    labels = [str(item[0]) for item in ranking][::-1]
    values = [float(item[1]) for item in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="#457b9d")
    ax.set_xlabel("Swing in monthly net profit for +/-10% change")
    ax.set_title("Sensitivity Ranking of Profit Drivers")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Any, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) with charts to ``EVALUATION_DIR``.

    ``analysis_results`` is the ``analyze_costs_and_profits`` dict, with or
    without the ``perform_sensitivity_analysis`` keys merged in. Returns the path
    of the written ``.md`` file.
    """
    if "sensitivity_analysis" not in analysis_results or "suggestions" not in analysis_results:
        extra = perform_sensitivity_analysis(project, analysis_results)
        merged = {**analysis_results, **extra}
    else:
        merged = dict(analysis_results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    break_even_png = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    sensitivity_png = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _draw_break_even_chart(merged, break_even_png)
    _draw_sensitivity_chart(merged["sensitivity_analysis"], sensitivity_png)

    orders = float(merged["predicted_daily_orders"])
    price = float(merged["avg_item_price"])
    fixed = float(merged["monthly_fixed_cost"])
    breakdown = merged.get("fixed_cost_breakdown", {})
    monthly_revenue = float(merged.get("monthly_revenue", orders * DAYS_PER_MONTH * price))
    monthly_variable = float(merged.get("monthly_variable_cost", 0.0))
    net_profit = float(merged["net_profit"])

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("| --- | --- |")
    for category, ratio in project.categories.items():
        lines.append(f"| {category} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {orders:.2f} orders/day |")
    lines.append(f"| Customer unit price | {price:.2f} |")
    lines.append(f"| Gross profit margin | {float(merged['gross_profit_margin']):.2f}% |")
    lines.append(f"| Monthly net profit | {_money(net_profit)} |")
    lines.append(f"| Payback period | {_payback_text(float(merged['payback_period_months']))} |")
    lines.append(f"| Monthly revenue | {_money(monthly_revenue)} |")
    lines.append(f"| Contribution per order | {float(merged.get('contribution_per_order', 0.0)):.2f} |")
    lines.append("")

    stages = merged.get("conversion_stages", [])
    if stages:
        lines.append("## 3. Order Volume Conversion Chain")
        lines.append("")
        lines.append("| Stage | Conversion rate | Volume (per day) |")
        lines.append("| --- | --- | --- |")
        for stage in stages:
            lines.append(
                f"| {stage['stage_name']} | {float(stage['conversion_rate']):.2%} | "
                f"{float(stage['volume']):.2f} |"
            )
        lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    lines.append(f"| Rent | Fixed | {_money(float(breakdown.get('rent', 0.0)))} |")
    lines.append(f"| Core personnel salaries | Fixed | {_money(float(breakdown.get('labor', 0.0)))} |")
    lines.append(f"| Marketing / promotion | Fixed | {_money(float(breakdown.get('marketing', 0.0)))} |")
    lines.append(f"| Equipment depreciation | Fixed | {_money(float(breakdown.get('depreciation', 0.0)))} |")
    lines.append(f"| Ingredients, packaging, commission, platform fees | Variable | {_money(monthly_variable)} |")
    lines.append("")
    lines.append(
        f"Ingredient bulk-purchase discount applied: {float(merged.get('ingredient_discount_rate', 0.0)):.0%}."
    )
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"- Monthly fixed costs: {_money(fixed)}")
    lines.append(f"- Variable cost per order: {float(merged.get('variable_cost_per_order', 0.0)):.2f}")
    lines.append(f"- Contribution margin ratio: {float(merged.get('contribution_margin_ratio', 0.0)):.2%}")
    lines.append(f"- Break-even volume: {_break_even_text(float(merged['break_even_daily_orders']))}")
    lines.append("")
    lines.append(f"![Break-even chart]({break_even_png.name})")
    lines.append("")

    lines.append("### Sensitivity ranking (impact on monthly net profit)")
    lines.append("")
    lines.append("| Rank | Factor | Impact (+/-10% swing) |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(merged["sensitivity_analysis"], start=1):
        lines.append(f"| {rank} | {factor} | {float(impact):,.2f} |")
    lines.append("")
    lines.append(f"![Sensitivity chart]({sensitivity_png.name})")
    lines.append("")

    lines.append("## 6. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(merged["suggestions"], start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
