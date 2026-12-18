"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
DAYS_PER_MONTH = 30


def _merge_sensitivity(project: Project, analysis_results: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))
    return merged


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.2%}"


def _months(value: float) -> str:
    if math.isinf(value):
        return "Never (investment not recovered)"
    return f"{value:.1f} months"


def _orders(value: float) -> str:
    if math.isinf(value):
        return "Not reachable"
    return f"{value:.1f}"


def _draw_break_even_chart(project: Project, results: Dict[str, Any], chart_path: Path) -> None:
    unit_price = float(results["avg_item_price"])
    fixed_costs = float(results["monthly_fixed_costs"])
    variable_ratio = float(results["variable_cost_ratio"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper_candidates = [predicted * 2.0, 1.0]
    if math.isfinite(break_even):
        upper_candidates.append(break_even * 2.0)
    x_max = max(upper_candidates)

    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * unit_price for x in xs]
    total_cost = [fixed_costs + r * variable_ratio for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Monthly total cost", color="tab:orange")
    ax.axvline(predicted, linestyle="--", color="green", label=f"Predicted orders ({predicted:.1f}/day)")
    if math.isfinite(break_even):
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * unit_price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f}/day)",
        )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"{project.name} break-even analysis")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _render_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    lines = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude}, {project.latitude} |")
    add(f"| Average item price (list) | {_money(project.avg_item_price)} |")
    add(f"| Customer unit price after subsidy | {_money(results['avg_item_price'])} |")
    add(f"| Platform subsidy rate | {_pct(project.platform_subsidy_rate)} |")
    add(f"| Price elasticity | {project.price_elasticity} |")
    add(f"| Category influence factor | {project.category_influence_factor} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Share |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {_pct(ratio)} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily orders | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price | {_money(results['avg_item_price'])} |")
    add(f"| Monthly revenue | {_money(results['monthly_revenue'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Annual net profit | {_money(results['annual_net_profit'])} |")
    add(f"| Payback period | {_months(results['payback_period_months'])} |")
    add(f"| Weekday average orders | {_orders(results.get('weekday_orders') or 0.0)} |")
    add(f"| Weekend average orders | {_orders(results.get('weekend_orders') or 0.0)} |")
    add(f"| Holiday average orders | {_orders(results.get('holiday_orders') or 0.0)} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount |")
    add("| --- | --- | --- |")
    for item, amount in results["variable_cost_breakdown"].items():
        add(f"| {item} | Variable | {_money(amount)} |")
    for item, amount in results["fixed_cost_breakdown"].items():
        add(f"| {item} | Fixed | {_money(amount)} |")
    add("")
    add(f"- Variable cost ratio: {_pct(results['variable_cost_ratio'])}")
    add(f"- Contribution per order: {_money(results['contribution_per_order'])}")
    add(f"- Bulk ingredient discount applied: {_pct(results['bulk_ingredient_discount'])}")
    add(f"- Delivery subsidy discount applied: {_pct(results['delivery_subsidy_discount'])}")
    add("")
    add("### Unit contribution by category")
    add("")
    add("| Category | Unit contribution |")
    add("| --- | --- |")
    for name, value in results["category_unit_contribution"].items():
        add(f"| {name} | {_money(value)} |")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"- Break-even average daily orders: {_orders(results['break_even_daily_orders'])}")
    add(f"- Safety margin: {_pct(results['safety_margin_ratio'])}")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add("| Daily orders | Revenue | Total cost | Net profit |")
    add("| --- | --- | --- | --- |")
    for scenario in results["break_even_scenarios"]:
        add(
            f"| {scenario['daily_orders']:.1f} | {_money(scenario['revenue'])} | "
            f"{_money(scenario['total_cost'])} | {_money(scenario['net_profit'])} |"
        )
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Impact of a +10% change in each factor on monthly net profit (ranked by absolute impact).")
    add("")
    add("| Rank | Factor | Net profit change |")
    add("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(results["sensitivity_analysis"], start=1):
        add(f"| {rank} | {factor} | {impact:+.2f}% |")
    add("")

    add("## 6. Suggestions")
    add("")
    for suggestion in results["suggestions"]:
        add(f"- {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart (PNG).

    Returns the path of the written .md file as a string.
    """
    results = _merge_sensitivity(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    markdown = _render_markdown(project, results, chart_name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
