"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
PAYBACK_TARGET_MONTHS = 36.0


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "never pays back"
    return f"{value:.1f} months"


def _draw_break_even_chart(project, results: Dict[str, Any], path: Path) -> None:
    predicted = float(results["predicted_daily_orders"])
    revenue_per_order = float(results["revenue_per_order"])
    variable_per_order = float(results["variable_cost_per_order"])
    daily_fixed = float(results["daily_fixed_cost"])
    break_even = float(results["break_even_orders_daily"])

    candidates = [predicted * 2.0, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.5)
    x_max = max(candidates)

    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * revenue_per_order for x in xs]
    cost = [daily_fixed + x * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Daily revenue")
    ax.plot(xs, cost, color="tab:orange", label="Daily total cost")
    ax.axvline(predicted, color="green", linestyle="--", label=f"Predicted orders ({predicted:.1f}/day)")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * revenue_per_order],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Daily amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project, analysis_results: Dict[str, Any]) -> str:
    """Write a feasibility report in Markdown and the break-even chart.

    Returns the path of the written .md file as a string.
    """
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        merged = dict(analysis_results)
    else:
        sensitivity = perform_sensitivity_analysis(project, analysis_results)
        merged = {**analysis_results, **sensitivity}

    prediction = predict_daily_orders(project)
    curves = prediction["volume_curves"]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, merged, chart_path)

    payback = float(merged["payback_period_months"])
    net_profit = float(merged["net_profit"])
    feasible = net_profit > 0 and math.isfinite(payback) and payback <= PAYBACK_TARGET_MONTHS
    conclusion = (
        "FEASIBLE: the store is profitable and pays back within the target horizon."
        if feasible
        else "NOT YET FEASIBLE: the store needs adjustments before investment is justified."
    )

    lines = []
    lines.append(f"# Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")
    lines.append("### Category proportions")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("| --- | --- |")
    for category, ratio in project.categories.items():
        lines.append(f"| {category} | {_pct(float(ratio))} |")
    lines.append("")

    lines.append("## 2. Order Volume Forecast")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Exposure rate | {_pct(prediction['exposure_rate'])} |")
    lines.append(f"| Category match factor | {prediction['category_match_factor']:.3f} |")
    lines.append(f"| In-store conversion rate | {_pct(prediction['in_store_conversion_rate'])} |")
    lines.append(f"| Order conversion rate | {_pct(prediction['order_conversion_rate'])} |")
    lines.append(f"| Platform subsidy rate | {_pct(prediction['subsidy_rate'])} |")
    lines.append(f"| Price elasticity coefficient | {prediction['price_elasticity']:.2f} |")
    lines.append(f"| Category influence factor | {prediction['category_influence']:.2f} |")
    lines.append(f"| Average daily order volume | {merged['predicted_daily_orders']:.1f} |")
    lines.append("")
    lines.append("### Volume fluctuation curves (orders/day)")
    lines.append("")
    lines.append("| Period | Orders/day |")
    lines.append("| --- | --- |")
    lines.append(f"| Weekday | {curves['weekday']:.1f} |")
    lines.append(f"| Weekend | {curves['weekend']:.1f} |")
    lines.append(f"| Holiday | {curves['holiday']:.1f} |")
    lines.append("")

    lines.append("## 3. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {merged['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(merged['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {_pct(merged['gross_profit_margin'])} |")
    lines.append(f"| Contribution margin ratio | {_pct(merged['contribution_margin_ratio'])} |")
    lines.append(f"| Monthly revenue | {_money(merged['monthly_revenue'])} |")
    lines.append(f"| Net profit (monthly) | {_money(net_profit)} |")
    lines.append(f"| Payback period | {_months(payback)} |")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Expense category | Monthly amount |")
    lines.append("| --- | --- | --- | --- |")
    for item in merged["cost_structure"]:
        lines.append(
            f"| {item['name']} | {item['cost_type']} | {item['expense_category']} | "
            f"{_money(float(item['monthly_amount']))} |"
        )
    lines.append("")
    lines.append(f"- Unit variable cost: {_money(merged['variable_cost_per_order'])}")
    lines.append(f"- Unit contribution: {_money(merged['contribution_per_order'])}")
    discounts = merged.get("tier_discounts", {})
    lines.append(
        "- Tiered discounts applied: ingredient bulk "
        f"{_pct(float(discounts.get('ingredient_bulk', 0.0)))}, delivery subsidy "
        f"{_pct(float(discounts.get('delivery_subsidy', 0.0)))}"
    )
    lines.append("")
    lines.append("### Category contribution")
    lines.append("")
    lines.append("| Category | Share | Daily contribution |")
    lines.append("| --- | --- | --- |")
    for category, info in merged.get("category_contributions", {}).items():
        lines.append(
            f"| {category} | {_pct(info['share'])} | {_money(info['daily_contribution'])} |"
        )
    lines.append("")

    lines.append("## 5. Break-Even Analysis")
    lines.append("")
    lines.append(f"- Break-even orders per day: {_fmt_orders(merged['break_even_orders_daily'])}")
    lines.append(f"- Break-even revenue per day: {_money(merged['break_even_revenue_daily'])}")
    lines.append(f"- Daily fixed cost: {_money(merged['daily_fixed_cost'])}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Change in monthly net profit when each parameter increases by 10%.")
    lines.append("")
    lines.append("| Rank | Parameter | Net profit change |")
    lines.append("| --- | --- | --- |")
    for rank, (name, value) in enumerate(merged["sensitivity_analysis"], start=1):
        lines.append(f"| {rank} | {name} | {_money(float(value))} |")
    lines.append("")

    lines.append("## 7. Suggestions")
    lines.append("")
    for suggestion in merged["suggestions"]:
        lines.append(f"- {suggestion}")
    lines.append("")

    lines.append("## 8. Conclusion")
    lines.append("")
    lines.append(conclusion)
    lines.append("")

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)


def _fmt_orders(value: float) -> str:
    if not math.isfinite(value):
        return "N/A (no positive unit contribution)"
    return f"{value:.1f}"
