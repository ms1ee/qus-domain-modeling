"""Markdown feasibility report generation with break-even and sensitivity charts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import compute_break_even_curve, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.1%}" if math.isfinite(value) else "N/A"


def _payback_text(months: float) -> str:
    if not math.isfinite(months):
        return "Never (net profit is not positive)"
    return f"{months:.1f} months"


def _orders_text(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "Not reachable (non-positive contribution)"


def _break_even_chart(results: Dict[str, Any], path: Path) -> None:
    curve = compute_break_even_curve(results)
    params = results["economic_params"]
    price = params["unit_price"]
    days = params["operating_days"]
    break_even = curve["break_even_orders_per_day"]
    current = curve["current_orders"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(curve["orders"], curve["revenue"], color="tab:green", label="Revenue")
    ax.plot(curve["orders"], curve["total_cost"], color="tab:red", label="Total cost")
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray", label=f"Break-even: {break_even:.1f} orders/day")
        ax.scatter([break_even], [break_even * price * days], color="black", zorder=5)
    ax.scatter([current], [current * price * days], color="tab:blue", zorder=5,
               label=f"Forecast: {current:.1f} orders/day")
    ax.set_title("Cost-Volume-Profit (Break-even) Analysis")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _sensitivity_chart(ranking: List[Tuple[str, float]], path: Path) -> None:
    labels = [name for name, _ in ranking][::-1]
    values = [value for _, value in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color="tab:blue")
    ax.set_title("Sensitivity of Monthly Net Profit (+/-10% change)")
    ax.set_xlabel("Average absolute change in monthly net profit")
    ax.grid(True, axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: Dict[str, Any], be_chart: str, sens_chart: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    add(f"| Average item price | {_money(project.avg_item_price)} |")
    add(f"| Initial investment | {_money(project.initial_investment)} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Ratio |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.1%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {results['predicted_daily_orders']:.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results['customer_unit_price'])} |")
    add(f"| Gross profit margin | {_pct(results['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_money(results['net_profit'])} |")
    add(f"| Net profit margin | {_pct(results['net_profit_margin'])} |")
    add(f"| Payback period | {_payback_text(results['payback_period_months'])} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("### Variable costs per order")
    add("")
    add("| Item | Amount per order |")
    add("| --- | --- |")
    for name, amount in results["cost_structure_per_order"].items():
        add(f"| {name.replace('_', ' ').capitalize()} | {_money(amount)} |")
    add(f"| **Total variable cost** | **{_money(results['variable_cost_per_order'])}** |")
    add("")
    add("### Fixed costs per month")
    add("")
    add("| Item | Amount per month |")
    add("| --- | --- |")
    for name, amount in results["fixed_cost_breakdown"].items():
        add(f"| {name.capitalize()} | {_money(amount)} |")
    add(f"| **Total fixed cost** | **{_money(results['monthly_fixed_cost'])}** |")
    add("")
    add(f"Contribution per order: {_money(results['contribution_per_order'])} "
        f"({_pct(results['contribution_margin_ratio'])} of price).")
    add("")
    add("### Unit contribution by category")
    add("")
    add("| Category | Contribution per order |")
    add("| --- | --- |")
    for name, value in results["category_contribution"].items():
        add(f"| {name} | {_money(value)} |")
    add("")

    add("## 4. Break-even (Cost-Volume-Profit) Analysis")
    add("")
    add(f"- Break-even volume: **{_orders_text(results['break_even_orders_per_day'])}** orders per day")
    add(f"- Forecast volume: **{results['predicted_daily_orders']:.1f}** orders per day")
    add("")
    add(f"![Break-even chart]({Path(be_chart).name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Impact is the average absolute change in monthly net profit for a 10% change in each factor.")
    add("")
    add("| Rank | Factor | Impact on monthly net profit |")
    add("| --- | --- | --- |")
    for rank, (name, value) in enumerate(results["sensitivity_analysis"], start=1):
        add(f"| {rank} | {name} | {_money(value)} |")
    add("")
    add(f"![Sensitivity chart]({Path(sens_chart).name})")
    add("")

    add("## 6. Operational Improvement Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and charts; return the report path."""
    results = dict(analysis_results)
    if "suggestions" not in results or "sensitivity_analysis" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    be_chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    sens_chart_path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _break_even_chart(results, be_chart_path)
    _sensitivity_chart(results["sensitivity_analysis"], sens_chart_path)

    markdown = _build_markdown(project, results, str(be_chart_path), str(sens_chart_path))
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
