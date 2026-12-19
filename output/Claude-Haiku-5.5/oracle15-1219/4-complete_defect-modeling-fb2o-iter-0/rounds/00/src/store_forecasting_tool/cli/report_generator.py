"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from ..analysis.cost_analyzer import perform_sensitivity_analysis
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
INVALID_FILENAME_CHARS = '\\/:*?"<>|'
INFINITE = float("inf")


def _safe_name(name: str) -> str:
    return "".join("_" if ch in INVALID_FILENAME_CHARS else ch for ch in name) or "project"


def _money(value: Any) -> str:
    number = float(value)
    if not math.isfinite(number):
        return "N/A"
    return f"{number:,.2f}"


def _months(value: Any) -> str:
    number = float(value)
    if not math.isfinite(number):
        return "Never pays back"
    return f"{number:.1f} months"


def _ratio(value: Any) -> str:
    number = float(value)
    if not math.isfinite(number):
        return "N/A"
    return f"{number:.2%}"


def _feasibility_conclusion(results: Dict[str, Any]) -> str:
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", INFINITE))
    if net <= 0 or not math.isfinite(payback):
        return "Not feasible under current assumptions (negative net profit or no payback)."
    if payback <= 24:
        return f"Highly feasible: payback within 24 months ({payback:.1f} months)."
    if payback <= 36:
        return f"Feasible: payback within 36 months ({payback:.1f} months)."
    return f"Marginally feasible: payback exceeds 36 months ({payback:.1f} months)."


def _draw_break_even_chart(project: Project, results: Dict[str, Any], output_path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    days = float(results.get("operating_days", project.operating_days))
    base_price = float(results.get("avg_item_price", project.avg_item_price))
    variable_rate = float(results.get("variable_cost_rate", 0.0))
    fixed = float(results.get("monthly_fixed_costs", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", INFINITE))

    upper = max(predicted * 2.0, break_even * 1.5 if math.isfinite(break_even) else 0.0, 50.0)
    xs = [upper * i / 100.0 for i in range(101)]

    fig, ax = plt.subplots(figsize=(9, 5.5))
    scenarios = ((0.9, "tab:orange"), (1.0, "tab:blue"), (1.1, "tab:green"))
    for multiplier, color in scenarios:
        price = base_price * multiplier
        revenue = [x * days * price for x in xs]
        cost = [fixed + variable_rate * value for value in revenue]
        ax.plot(xs, revenue, color=color, label=f"Revenue (price x{multiplier:.1f})")
        ax.plot(xs, cost, color=color, linestyle="--", label=f"Total cost (price x{multiplier:.1f})")

        denominator = days * price * (1.0 - variable_rate)
        if denominator > 0:
            scenario_break_even = fixed / denominator
            if scenario_break_even <= upper:
                break_even_revenue = scenario_break_even * days * price
                ax.scatter([scenario_break_even], [break_even_revenue], color=color, zorder=5)
                ax.annotate(
                    f"BE {scenario_break_even:.0f}/day",
                    (scenario_break_even, break_even_revenue),
                    textcoords="offset points",
                    xytext=(5, 8),
                    fontsize=8,
                    color=color,
                )

    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis - {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: Dict[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now().isoformat(timespec='seconds')}_")
    add("")
    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city or '-'} |")
    add(f"| Region | {project.area or '-'} |")
    add(f"| Business district type | {project.business_circle_type or '-'} |")
    add(f"| Coordinates (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |")
    add(f"| Operating days per month | {project.operating_days} |")
    add("")
    add("### Category composition")
    add("")
    add("| Category | Proportion |")
    add("| --- | --- |")
    for name, ratio in project.categories.items():
        add(f"| {name} | {ratio:.2%} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {float(results.get('predicted_daily_orders', 0.0)):.1f} |")
    add(f"| Customer unit price (after subsidy) | {_money(results.get('avg_item_price', 0.0))} |")
    add(f"| Monthly revenue | {_money(results.get('monthly_revenue', 0.0))} |")
    add(f"| Gross profit margin | {_ratio(results.get('gross_profit_margin', 0.0))} |")
    add(f"| Monthly net profit | {_money(results.get('net_profit', 0.0))} |")
    add(f"| Payback period | {_months(results.get('payback_period_months', INFINITE))} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    breakdown = results.get("cost_breakdown", {})
    add("| Type | Item | Monthly amount (CNY) |")
    add("| --- | --- | --- |")
    for item, amount in breakdown.get("fixed", {}).items():
        add(f"| Fixed | {item} | {_money(amount)} |")
    for item, amount in breakdown.get("variable", {}).items():
        add(f"| Variable | {item} | {_money(amount)} |")
    add("")
    add(f"- Variable cost rate: {_ratio(results.get('variable_cost_rate', 0.0))}")
    add(f"- Unit contribution: {_money(results.get('unit_contribution', 0.0))} CNY per order")
    add(f"- Contribution margin ratio: {_ratio(results.get('contribution_margin_ratio', 0.0))}")
    tiers = results.get("tiers_applied", [])
    if tiers:
        add(f"- Tiered cost rules applied: {', '.join(tiers)}")
    add("")
    category_contribution = results.get("category_unit_contribution", {})
    if category_contribution:
        add("### Unit contribution by category")
        add("")
        add("| Category | Unit contribution (CNY) |")
        add("| --- | --- |")
        for name, value in category_contribution.items():
            add(f"| {name} | {_money(value)} |")
        add("")

    add("## 4. Break-even Analysis")
    add("")
    add(f"- Break-even daily orders: {_money(results.get('break_even_daily_orders', INFINITE))}")
    add(f"- Break-even monthly revenue: {_money(results.get('break_even_revenue', INFINITE))} CNY")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("Net profit swing for a +/-10% change in each parameter (higher means more sensitive).")
    add("")
    add("| Rank | Parameter | Net profit swing (CNY/month) |")
    add("| --- | --- | --- |")
    for rank, item in enumerate(results.get("sensitivity_analysis", []), start=1):
        name, impact = item[0], item[1]
        add(f"| {rank} | {name} | {_money(impact)} |")
    add("")

    add("## 6. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 7. Feasibility Conclusion")
    add("")
    add(_feasibility_conclusion(results))
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path of the written ``.md`` file. The chart is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe_name(project.name)

    chart_name = f"{safe}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results, chart_name)
    md_path = EVALUATION_DIR / f"{safe}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
