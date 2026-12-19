"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..core.project_models import Project  # noqa: E402

DAYS_PER_MONTH = 30
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_FACTORS = (0.50, 0.75, 1.00, 1.25, 1.50)


def _save_break_even_chart(project: Project, analysis_results: dict) -> Path:
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    fixed = float(analysis_results["fixed_monthly_costs"])
    var_per_order = float(analysis_results["variable_cost_per_order"])
    break_even = float(analysis_results["break_even_daily_orders"])

    upper = max(orders * 1.8, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    xs = np.linspace(0.0, upper, 200)
    revenue = xs * price * DAYS_PER_MONTH
    cost = fixed + xs * var_per_order * DAYS_PER_MONTH

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")
    if math.isfinite(break_even):
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH], color="black", zorder=5,
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.scatter([orders], [orders * price * DAYS_PER_MONTH], color="green", marker="x", s=80, zorder=5,
               label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never pays back under current assumptions"
    return f"{value:.1f} months"


def _break_even_text(value: float) -> str:
    if not math.isfinite(value):
        return "N/A (contribution per order is not positive)"
    return f"{value:.1f} orders/day"


def _build_markdown(project: Project, analysis: dict, chart_name: str) -> str:
    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    lines.append(f"| Initial investment | {_money(project.initial_investment)} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(analysis['avg_item_price'])} |")
    lines.append(f"| Monthly revenue | {_money(analysis['monthly_revenue'])} |")
    lines.append(f"| Gross profit margin | {analysis['gross_profit_margin']:.2%} |")
    lines.append(f"| Monthly net profit | {_money(analysis['net_profit'])} |")
    lines.append(f"| Payback period | {_payback_text(analysis['payback_period_months'])} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Monthly amount | Type |")
    lines.append("| --- | --- | --- |")
    breakdown = analysis.get("cost_breakdown", {})
    cost_types = {
        "ingredient_cost": "Variable",
        "packaging_cost": "Variable",
        "commission_cost": "Variable",
        "platform_fee_cost": "Variable",
        "monthly_rent": "Fixed",
        "monthly_labor_cost": "Fixed",
        "monthly_marketing_cost": "Fixed",
        "equipment_depreciation": "Fixed",
    }
    for key, kind in cost_types.items():
        if key in breakdown:
            label = key.replace("_", " ").capitalize()
            lines.append(f"| {label} | {_money(breakdown[key])} | {kind} |")
    lines.append("")
    lines.append(f"- Contribution per order: {_money(analysis['contribution_per_order'])} "
                 f"({analysis['contribution_margin_ratio']:.2%} of unit price)")
    tiers = analysis.get("tier_flags", {})
    if tiers.get("bulk_ingredient_discount"):
        lines.append("- Bulk ingredient discount tier applied.")
    if tiers.get("delivery_subsidy"):
        lines.append("- Delivery subsidy tier applied.")
    lines.append("")

    categories = analysis.get("category_contributions", {})
    if categories:
        lines.append("### Category unit contribution")
        lines.append("")
        lines.append("| Category | Share | Unit revenue | Unit contribution |")
        lines.append("| --- | --- | --- | --- |")
        for name, values in categories.items():
            lines.append(
                f"| {name} | {values['share']:.2%} | {_money(values['unit_revenue'])} | "
                f"{_money(values['unit_contribution'])} |"
            )
        lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even order volume: {_break_even_text(analysis['break_even_daily_orders'])}")
    lines.append(f"- Fixed monthly costs (incl. depreciation): {_money(analysis['fixed_monthly_costs'])}")
    lines.append("")
    lines.append("| Order volume scenario | Orders/day | Monthly net profit |")
    lines.append("| --- | --- | --- |")
    price = analysis["avg_item_price"]
    var_per_order = analysis["variable_cost_per_order"]
    fixed = analysis["fixed_monthly_costs"]
    base_orders = analysis["predicted_daily_orders"]
    for factor in SCENARIO_FACTORS:
        orders = base_orders * factor
        net = orders * (price - var_per_order) * DAYS_PER_MONTH - fixed
        label = "Predicted" if factor == 1.0 else f"{factor:.0%} of predicted"
        lines.append(f"| {label} | {orders:.1f} | {_money(net)} |")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    sensitivity = analysis.get("sensitivity_analysis")
    if sensitivity:
        lines.append("## 5. Sensitivity Ranking")
        lines.append("")
        lines.append("Impact is the percentage change in monthly net profit for a 10% change in each factor.")
        lines.append("")
        lines.append("| Rank | Factor | Impact on net profit (%) |")
        lines.append("| --- | --- | --- |")
        for rank, (factor, impact) in enumerate(sensitivity, start=1):
            lines.append(f"| {rank} | {factor} | {impact:+.2f} |")
        lines.append("")

    curves = analysis.get("fluctuation_curves")
    if curves:
        lines.append("## 6. Order Fluctuation Curves")
        lines.append("")
        lines.append("| Day type | Expected orders/day |")
        lines.append("| --- | --- |")
        lines.append(f"| Weekday | {curves['weekday']:.1f} |")
        lines.append(f"| Weekend | {curves['weekend']:.1f} |")
        lines.append(f"| Holiday | {curves['holiday']:.1f} |")
        lines.append("")

    suggestions = analysis.get("suggestions")
    if suggestions:
        lines.append("## 7. Recommendations")
        lines.append("")
        for text in suggestions:
            lines.append(f"- {text}")
        lines.append("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    analysis_results is the dict from analyze_costs_and_profits, optionally
    merged with the perform_sensitivity_analysis keys. Returns the path of
    the written Markdown file as a string.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _save_break_even_chart(project, analysis_results)
    markdown = _build_markdown(project, analysis_results, chart_path.name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
