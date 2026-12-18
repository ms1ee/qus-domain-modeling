"""Markdown feasibility report and break-even / order-curve chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.constants import DAYS_PER_MONTH, WEEKDAY_NAMES  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _pct(value: float) -> str:
    return f"{value:.1%}"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never (store does not pay back at current parameters)"
    return f"{value:.1f} months"


def _break_even_text(value: float) -> str:
    if not math.isfinite(value):
        return "Not reachable (no positive contribution per order)"
    return f"{value:.1f} orders/day"


def _plot_break_even(project, results: Dict[str, Any]) -> Path:
    price = float(results["avg_item_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(predicted * 1.8, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.axvline(predicted, linestyle="--", color="green", label=f"Forecast ({predicted:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_order_curves(project, results: Dict[str, Any]) -> Path:
    profile = results["weekly_order_profile"]
    curves = results["period_order_curves"]
    days = list(WEEKDAY_NAMES)
    values = [float(profile[d]) for d in days]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.bar(days, values, color="tab:blue")
    ax1.axhline(float(results["predicted_daily_orders"]), color="green", linestyle="--", label="Average")
    ax1.set_title("Weekly order fluctuation (STL-based)")
    ax1.set_ylabel("Orders per day")
    ax1.legend()

    labels = ["Weekday", "Weekend", "Holiday"]
    period_values = [
        float(curves["weekday"]),
        float(curves["weekend"]),
        float(curves["holiday"]),
    ]
    ax2.bar(labels, period_values, color=["tab:blue", "tab:purple", "tab:red"])
    ax2.set_title("Orders by period type")
    ax2.set_ylabel("Orders per day")

    fig.suptitle(f"Order volume curves: {project.name}")
    fig.tight_layout()
    path = EVALUATION_DIR / f"{project.name}_order_curve.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project, results: Dict[str, Any], chart_name: str, curve_name: str) -> str:
    ratios = results["cost_ratios"]
    categories = project.categories
    total_ratio = sum(categories.values()) or 1.0
    category_text = ", ".join(f"{k} {v / total_ratio:.0%}" for k, v in categories.items())
    profile = results["weekly_order_profile"]
    curves = results["period_order_curves"]
    ranking = results.get("sensitivity_analysis", [])
    suggestions = results.get("suggestions", [])

    lines = []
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
    lines.append(f"| Category mix | {category_text} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price | {_money(results['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    lines.append(f"| Net profit (monthly) | {_money(results['net_profit'])} |")
    lines.append(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    lines.append(f"| Break-even orders | {_break_even_text(results['break_even_daily_orders'])} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Forecast stage | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Exposure (customer flow x location factor) | {results['exposure']:.1f} |")
    lines.append(f"| In-store conversion rate (category match {results['category_match']:.2f}) | {_pct(results['in_store_conversion_rate'])} |")
    lines.append(f"| Order conversion rate (after subsidy elasticity) | {_pct(results['order_conversion_rate'])} |")
    lines.append(f"| Platform subsidy rate | {_pct(results['platform_subsidy_rate'])} |")
    lines.append(f"| Price elasticity | {results['price_elasticity']:.2f} |")
    lines.append(f"| Demand uplift multiplier | {results['demand_uplift_multiplier']:.3f} |")
    lines.append(f"| Category influence factor | {results['category_influence_factor']:.2f} |")
    lines.append("")
    lines.append("Weekly order fluctuation (orders per day):")
    lines.append("")
    lines.append("| Day | Orders |")
    lines.append("| --- | --- |")
    for day in WEEKDAY_NAMES:
        lines.append(f"| {day} | {profile[day]:.1f} |")
    lines.append("")
    lines.append("| Period | Orders per day |")
    lines.append("| --- | --- |")
    lines.append(f"| Weekday | {curves['weekday']:.1f} |")
    lines.append(f"| Weekend | {curves['weekend']:.1f} |")
    lines.append(f"| Holiday | {curves['holiday']:.1f} |")
    lines.append("")
    lines.append(f"![Order volume curves]({curve_name})")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Item | Monthly amount / ratio |")
    lines.append("| --- | --- |")
    lines.append(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    lines.append(f"| Monthly rent (fixed) | {_money(results['fixed_cost_items']['rent'])} |")
    lines.append(f"| Equipment depreciation (fixed) | {_money(results['fixed_cost_items']['equipment_depreciation'])} |")
    lines.append(f"| Core labor (fixed) | {_money(results['fixed_cost_items']['core_labor'])} |")
    lines.append(f"| Marketing (fixed) | {_money(results['fixed_cost_items']['marketing'])} |")
    lines.append(f"| Total fixed costs | {_money(results['monthly_fixed_costs'])} |")
    lines.append(f"| Ingredient cost ratio (after tier discount {results['ingredient_discount']:.0%}) | {_pct(ratios['ingredient'])} |")
    lines.append(f"| Packaging cost ratio | {_pct(ratios['packaging'])} |")
    lines.append(f"| Commission ratio | {_pct(ratios['commission'])} |")
    lines.append(f"| Platform fee ratio (multiplier {results['platform_fee_multiplier']:.2f}) | {_pct(ratios['platform_fee'])} |")
    lines.append(f"| Contribution margin per order | {_money(results['contribution_margin_per_order'])} |")
    lines.append(f"| Contribution margin ratio | {_pct(results['contribution_margin_ratio'])} |")
    lines.append("")
    lines.append("Unit contribution by category:")
    lines.append("")
    lines.append("| Category | Unit contribution |")
    lines.append("| --- | --- |")
    for name, value in results["category_unit_contribution"].items():
        lines.append(f"| {name} | {_money(value)} |")
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"- Forecast average daily orders: {results['predicted_daily_orders']:.1f}")
    lines.append(f"- Break-even daily orders: {_break_even_text(results['break_even_daily_orders'])}")
    lines.append(f"- Safety margin over break-even: {_pct(results['safety_margin'])}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the absolute change in monthly net profit for a 10% change in each factor.")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (label, impact) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {label} | {_money(impact)} |")
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability")
    lines.append("")
    for label, impact in ranking[:3]:
        lines.append(f"- **{label}**: a 10% change shifts monthly net profit by {_money(impact)}")
    lines.append("")

    lines.append("## 8. Optimization Suggestions")
    lines.append("")
    for idx, text in enumerate(suggestions, start=1):
        lines.append(f"{idx}. {text}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report (Markdown) with charts. Returns the path of the .md file."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _plot_break_even(project, results)
    curve_path = _plot_order_curves(project, results)

    markdown = _build_markdown(project, results, chart_path.name, curve_path.name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
