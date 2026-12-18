"""Markdown feasibility report generation with CVP and weekly fluctuation charts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict

from ..analysis.cost_analyzer import analyze_costs_and_profits, perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import Project
from ..core.validation import validate_project

# src/store_forecasting_tool/cli/report_generator.py -> <task root>/evaluation
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "N/A"
    return f"{value:,.2f}"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "Never (does not pay back)"
    return f"{value:.1f} months"


def _orders(value: float) -> str:
    if not math.isfinite(value):
        return "N/A (contribution per order <= 0)"
    return f"{value:.1f} orders/day"


def _plot_break_even_chart(project: Project, results: Dict) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    fixed = float(results["monthly_fixed_cost"])
    contribution = float(results["contribution_per_order"])
    variable_per_order = price - contribution
    break_even = float(results["break_even_daily_orders"])

    upper = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price * 30 for x in xs]
    total_cost = [fixed + x * variable_per_order * 30 for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:red")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * price * 30],
            marker="*",
            s=220,
            color="gold",
            edgecolors="black",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.scatter(
        [orders],
        [orders * price * 30],
        marker="o",
        s=80,
        color="green",
        zorder=6,
        label=f"Forecast ({orders:.1f} orders/day)",
    )
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_weekly_chart(project: Project, prediction: Dict) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    labels = list(prediction["weekly_index"].keys())
    values = list(prediction["fluctuation_curve"])

    fig, ax = plt.subplots(figsize=(8, 4.5))
    bars = ax.bar(labels, values, color="tab:orange")
    ax.axhline(prediction["predicted_daily_orders"], color="gray", linestyle="--", label="Average daily orders")
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}", ha="center", va="bottom", fontsize=8)
    ax.set_ylabel("Orders per day")
    ax.set_title(f"STL weekly order fluctuation: {project.name}")
    ax.legend()
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_weekly_fluctuation.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(
    project: Project,
    results: Dict,
    prediction: Dict,
    errors,
    warnings,
    break_even_name: str,
    weekly_name: str,
) -> str:
    fixed = results["fixed_cost_breakdown"]
    per_order = results["variable_cost_breakdown_per_order"]
    lines = []
    lines.append(f"# Store Feasibility Report: {project.name}")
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
    lines.append("| Category | Ratio |")
    lines.append("| --- | --- |")
    for name, ratio in project.categories.items():
        lines.append(f"| {name} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {_orders(results['predicted_daily_orders'])} |")
    lines.append(f"| Customer unit price (after subsidy) | {_money(results['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {results['gross_profit_margin']:.1f}% |")
    lines.append(f"| Monthly net profit | {_money(results['net_profit'])} |")
    lines.append(f"| Payback period | {_months(results['payback_period_months'])} |")
    lines.append(f"| Break-even volume | {_orders(results['break_even_daily_orders'])} |")
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    lines.append("| Stage | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Exposure (location-adjusted) | {prediction['exposure']:.1f} |")
    lines.append(f"| Location factor | {prediction['location_factor']:.2f} |")
    lines.append(f"| Category match score | {prediction['category_match_score']:.3f} |")
    lines.append(f"| In-store conversion | {prediction['in_store_conversion']:.1%} |")
    lines.append(f"| Order conversion (price-adjusted) | {prediction['order_conversion']:.1%} |")
    lines.append(f"| Subsidy rate / elasticity | {prediction['subsidy_rate']:.1%} / {prediction['price_elasticity']:.2f} |")
    lines.append(f"| Category influence factor | {prediction['category_influence_factor']:.2f} |")
    lines.append("")
    lines.append("### Fluctuation by period (orders/day)")
    lines.append("")
    lines.append("| Period | Orders/day |")
    lines.append("| --- | --- |")
    for period, value in prediction["period_daily_orders"].items():
        lines.append(f"| {period} | {value:.1f} |")
    lines.append("")
    lines.append("### Weekly index (STL)")
    lines.append("")
    lines.append("| Day | Index | Orders/day |")
    lines.append("| --- | --- | --- |")
    for (day, index), orders in zip(prediction["weekly_index"].items(), prediction["fluctuation_curve"]):
        lines.append(f"| {day} | {index:.3f} | {orders:.1f} |")
    lines.append("")
    lines.append(f"![Weekly order fluctuation]({weekly_name})")
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    lines.append("| Item | Amount |")
    lines.append("| --- | --- |")
    for item, amount in fixed.items():
        lines.append(f"| {item.replace('_', ' ')} | {_money(amount)} |")
    lines.append(f"| **Total fixed cost** | **{_money(results['monthly_fixed_cost'])}** |")
    lines.append("")
    lines.append("### Variable costs (per order)")
    lines.append("")
    lines.append("| Item | Amount |")
    lines.append("| --- | --- |")
    for item, amount in per_order.items():
        lines.append(f"| {item.replace('_', ' ')} | {_money(amount)} |")
    lines.append(f"| **Total variable cost per order** | **{_money(results['variable_cost_per_order'])}** |")
    lines.append("")
    lines.append(f"- Contribution per order: {_money(results['contribution_per_order'])} "
                 f"({results['contribution_margin_ratio']:.1f}% of unit price)")
    lines.append(f"- Ingredient bulk discount applied: {results['ingredient_discount']:.0%}")
    lines.append(f"- Delivery subsidy (platform fee reduction) applied: {results['delivery_subsidy_discount']:.0%}")
    lines.append("")

    lines.append("## 5. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({break_even_name})")
    lines.append("")
    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Each factor is moved by +/-10%; the swing is the change in monthly net profit range.")
    lines.append("")
    lines.append("| Rank | Factor | Net profit swing (monthly) |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, swing) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {factor} | {_money(float(swing))} |")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    lines.append("## 8. Data Validation")
    lines.append("")
    if not errors and not warnings:
        lines.append("No issues found.")
    for error in errors:
        lines.append(f"- ERROR: {error}")
    for warning in warnings:
        lines.append(f"- WARNING: {warning}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict) -> str:
    """Write a Markdown feasibility report and return the path of the .md file.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally
    merged with the output of ``perform_sensitivity_analysis``.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    break_even_path = _plot_break_even_chart(project, results)
    weekly_path = _plot_weekly_chart(project, prediction)
    errors, warnings = validate_project(project)

    markdown = _build_markdown(
        project,
        results,
        prediction,
        errors,
        warnings,
        break_even_path.name,
        weekly_path.name,
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
