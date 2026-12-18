"""Markdown feasibility report and chart generation."""
from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import OPERATING_DAYS, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if not math.isfinite(value):
        return "Never pays back (no positive net profit)"
    return f"{value:.1f} months"


def _draw_break_even_chart(analysis: dict, path: Path) -> None:
    price = float(analysis["avg_item_price"])
    variable_ratio = float(analysis["variable_cost_ratio"])
    fixed = float(analysis["monthly_fixed_cost"])
    orders = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    upper = max(orders * 2.0, (break_even * 1.5) if math.isfinite(break_even) else 0.0, 10.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price * OPERATING_DAYS for x in xs]
    cost = [fixed + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray", label=f"Break-even ({break_even:.1f} orders/day)")
    ax.scatter([orders], [orders * price * OPERATING_DAYS], color="red", zorder=5,
               label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title("Break-even analysis")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_weekly_chart(analysis: dict, path: Path) -> bool:
    curve = analysis.get("weekly_curve")
    labels = analysis.get("weekly_labels")
    if not curve or not labels:
        return False
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(labels, curve, color="tab:green")
    ax.set_xlabel("Day of week")
    ax.set_ylabel("Forecast daily orders")
    ax.set_title("Order volume fluctuation by day of week")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return True


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility analysis report (Markdown) with charts.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally merged
    with the output of ``perform_sensitivity_analysis``. Returns the path of the written .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(analysis, chart_path)

    weekly_name = f"{project.name}_weekly_orders_chart.png"
    has_weekly = _draw_weekly_chart(analysis, EVALUATION_DIR / weekly_name)

    breakdown = analysis.get("cost_breakdown", {})
    monthly_revenue = float(analysis.get("monthly_revenue", 0.0))
    categories = "; ".join(f"{k} {v:.0%}" for k, v in project.categories.items()) or "n/a"
    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    lines.append(f"| Category composition | {categories} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(analysis['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {analysis['gross_profit_margin']:.2f}% |")
    lines.append(f"| Monthly net profit | {_money(analysis['net_profit'])} |")
    lines.append(f"| Annual net profit | {_money(analysis.get('annual_net_profit', analysis['net_profit'] * 12))} |")
    lines.append(f"| Payback period | {_payback_text(analysis['payback_period_months'])} |")
    lines.append(f"| Break-even daily orders | {analysis.get('break_even_daily_orders', float('inf')):.1f} |"
                 if math.isfinite(analysis.get("break_even_daily_orders", math.inf))
                 else "| Break-even daily orders | Not reachable |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append(f"- Exposed customers (after location factor {analysis.get('location_factor', 1.0):.2f}): "
                 f"{analysis.get('exposed_customers', 0.0):.1f} per day")
    lines.append(f"- In-store conversion (category factor {analysis.get('category_factor', 1.0):.2f}): "
                 f"{analysis.get('in_store_conversion', 0.0):.2%}")
    lines.append(f"- Order conversion (price sensitivity, elasticity {analysis.get('price_elasticity', 0.0):.2f}, "
                 f"subsidy {analysis.get('subsidy_rate', 0.0):.1%}): {analysis.get('order_conversion', 0.0):.2%}")
    lines.append(f"- Weekday average orders: {analysis.get('weekday_orders', 0.0):.1f}")
    lines.append(f"- Weekend average orders: {analysis.get('weekend_orders', 0.0):.1f}")
    lines.append(f"- Holiday orders: {analysis.get('holiday_orders', 0.0):.1f}")
    lines.append("")
    if has_weekly:
        lines.append(f"![Order volume by day of week]({weekly_name})")
        lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount | Share of revenue |")
    lines.append("| --- | --- | --- | --- |")
    labels = {
        "ingredient": ("Ingredients", "Variable"),
        "packaging": ("Packaging", "Variable"),
        "commission": ("Platform commission", "Variable"),
        "platform_fee": ("Platform/payment fee", "Variable"),
        "rent": ("Rent", "Fixed"),
        "labor": ("Core personnel salaries", "Fixed"),
        "marketing": ("Promotional expenses", "Fixed"),
        "depreciation": ("Equipment depreciation", "Fixed"),
    }
    for key, (label, kind) in labels.items():
        amount = float(breakdown.get(key, 0.0))
        share = amount / monthly_revenue if monthly_revenue > 0 else 0.0
        lines.append(f"| {label} | {kind} | {_money(amount)} | {share:.2%} |")
    lines.append("")
    lines.append(f"- Variable cost ratio: {analysis.get('variable_cost_ratio', 0.0):.2%}")
    lines.append(f"- Contribution margin ratio: {analysis.get('contribution_margin_ratio', 0.0):.2%}")
    lines.append(f"- Unit contribution per order: {_money(analysis.get('unit_contribution', 0.0))}")
    contributions = analysis.get("category_unit_contribution", {})
    for name, value in contributions.items():
        lines.append(f"  - Category '{name}' unit contribution: {_money(value)}")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    be = analysis.get("break_even_daily_orders", math.inf)
    if math.isfinite(be):
        lines.append(f"The store breaks even at about {be:.1f} orders per day "
                     f"(predicted: {analysis['predicted_daily_orders']:.1f}).")
    else:
        lines.append("The store cannot break even at the current unit contribution.")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the change in monthly net profit caused by a +10% change in each factor.")
    lines.append("")
    lines.append("| Rank | Factor | Net profit impact |")
    lines.append("| --- | --- | --- |")
    ranking = analysis.get("sensitivity_analysis", [])
    for rank, (factor, impact) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {factor} | {impact:+.2f}% |")
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability")
    lines.append("")
    for factor, impact in ranking[:3]:
        direction = "increases" if impact > 0 else "decreases"
        lines.append(f"- **{factor}**: a 10% increase {direction} monthly net profit by {abs(impact):.2f}%.")
    lines.append("")

    lines.append("## 8. Optimization Suggestions")
    lines.append("")
    for index, suggestion in enumerate(analysis.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    notes = analysis.get("tier_notes", [])
    if notes:
        lines.append("## 9. Applied Cost Tiers")
        lines.append("")
        for note in notes:
            lines.append(f"- {note}")
        lines.append("")

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
