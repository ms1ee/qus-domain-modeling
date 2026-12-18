"""Markdown feasibility reports and break-even chart generation."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_UNREACHABLE,
    DAYS_PER_MONTH,
    PAYBACK_CAP_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.constants import BENCHMARKS  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIOS = (("Pessimistic (-30%)", 0.7), ("Base", 1.0), ("Optimistic (+30%)", 1.3))


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _plot_break_even_chart(project: Any, results: dict) -> Path:
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    fixed = float(results["monthly_fixed_costs"])
    cpo = float(results["contribution_per_order"])
    break_even = float(results["break_even_daily_orders"])
    has_break_even = cpo > 0 and break_even < BREAK_EVEN_UNREACHABLE

    max_x = max(orders * 1.6, 10.0)
    if has_break_even:
        max_x = max(max_x, break_even * 1.4)
    xs = [max_x * i / 100.0 for i in range(101)]
    variable_per_order = price - cpo
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    total_cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total monthly cost", color="tab:red")

    if has_break_even and break_even <= max_x:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even ({break_even:.1f} orders/day)")
        ax.scatter([break_even], [break_even * DAYS_PER_MONTH * price], color="black", zorder=6)

    for label, factor in SCENARIOS:
        x = orders * factor
        y = x * DAYS_PER_MONTH * price
        ax.scatter([x], [y], zorder=5)
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(5, 8), fontsize=8)

    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left")
    fig.tight_layout()

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _verdict(results: dict) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and payback <= BENCHMARKS["payback_months"]:
        return (f"Feasible: the store is profitable and the payback period is within the "
                f"{BENCHMARKS['payback_months']:.0f}-month benchmark.")
    if net > 0:
        return ("Conditionally feasible: the store is profitable, but the payback period "
                f"exceeds the {BENCHMARKS['payback_months']:.0f}-month benchmark.")
    return "Not feasible under current assumptions: monthly net profit is negative."


def _build_markdown(project: Any, results: dict, chart_name: str) -> str:
    lines: list[str] = []
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    cpo = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    break_even = float(results["break_even_daily_orders"])
    revenue = float(results["monthly_revenue"])
    payback = float(results["payback_period_months"])
    has_break_even = cpo > 0 and break_even < BREAK_EVEN_UNREACHABLE

    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.extend(_table(["Item", "Value"], [
        ["City", str(project.city)],
        ["Region", str(project.area)],
        ["Business district type", str(project.business_circle_type)],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Menu price", _money(float(results.get("menu_price", price)))],
        ["Initial investment", _money(float(project.initial_investment))],
    ]))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    payback_text = (f"Not paid back (capped at {PAYBACK_CAP_MONTHS:.0f} months)"
                    if payback >= PAYBACK_CAP_MONTHS else f"{payback:.1f} months")
    lines.extend(_table(["KPI", "Value"], [
        ["Average daily orders", f"{orders:.1f}"],
        ["Customer unit price", _money(price)],
        ["Gross profit margin", f"{float(results['gross_profit_margin']):.2f}%"],
        ["Monthly net profit", _money(float(results["net_profit"]))],
        ["Payback period", payback_text],
    ]))
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    lines.extend(_table(["Item", "Amount"], [
        [name.replace("_", " ").capitalize(), _money(float(value))]
        for name, value in results["fixed_cost_breakdown"].items()
    ] + [["Total fixed costs", _money(fixed)]]))
    lines.append("")
    lines.append("### Variable costs (monthly)")
    lines.append("")
    lines.extend(_table(["Item", "Amount"], [
        [name.replace("_", " ").capitalize(), _money(float(value))]
        for name, value in results["variable_cost_breakdown"].items()
    ] + [["Total variable costs", _money(float(results["monthly_variable_costs"]))]]))
    lines.append("")
    lines.append(f"- Food cost ratio: {float(results['food_cost_ratio']):.1%}")
    lines.append(f"- Labor cost ratio: {float(results['labor_cost_ratio']):.1%}")
    lines.append(f"- Rent cost ratio: {float(results['rent_cost_ratio']):.1%}")
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    be_text = f"{break_even:.1f} orders/day" if has_break_even else "Not reachable (non-positive contribution)"
    margin_text = (f"{(orders - break_even) / orders * 100:.1f}%"
                   if has_break_even and orders > 0 else "n/a")
    lines.extend(_table(["Metric", "Value"], [
        ["Contribution per order", _money(cpo)],
        ["Break-even daily orders", be_text],
        ["Forecast daily orders", f"{orders:.1f}"],
        ["Margin of safety", margin_text],
    ]))
    lines.append("")
    scenario_rows = []
    for label, factor in SCENARIOS:
        scenario_orders = orders * factor
        scenario_revenue = scenario_orders * DAYS_PER_MONTH * price
        scenario_net = scenario_orders * DAYS_PER_MONTH * cpo - fixed
        scenario_rows.append([label, f"{scenario_orders:.1f}", _money(scenario_revenue), _money(scenario_net)])
    lines.extend(_table(["Scenario", "Daily orders", "Monthly revenue", "Monthly net profit"], scenario_rows))
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    lines.append("## 5. Unit Contribution by Category")
    lines.append("")
    lines.extend(_table(["Category", "Unit contribution"], [
        [str(name), _money(float(value))]
        for name, value in results.get("unit_contribution_by_category", {}).items()
    ] or [["(none)", "-"]]))
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact of a +10% change in each factor on monthly net profit (percent).")
    lines.append("")
    lines.extend(_table(["Rank", "Factor", "Impact on net profit (%)"], [
        [str(i + 1), str(name), f"{float(value):+.2f}"]
        for i, (name, value) in enumerate(results.get("sensitivity_analysis", []))
    ] or [["-", "(none)", "-"]]))
    lines.append("")

    lines.append("## 7. Suggestions")
    lines.append("")
    for suggestion in results.get("suggestions", []):
        lines.append(f"- {suggestion}")
    lines.append("")

    lines.append("## 8. Feasibility Conclusion")
    lines.append("")
    lines.append(_verdict(results))
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _plot_break_even_chart(project, results)
    markdown = _build_markdown(project, results, chart_path.name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
