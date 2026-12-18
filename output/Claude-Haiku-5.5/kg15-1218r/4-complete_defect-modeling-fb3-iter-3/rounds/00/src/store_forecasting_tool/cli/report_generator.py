"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    calculate_monthly_net_profit,
    perform_sensitivity_analysis,
)
from ..config import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import compare_with_benchmarks, validate_project  # noqa: E402

SCENARIOS = (
    ("Pessimistic (-40%)", 0.6),
    ("Conservative (-20%)", 0.8),
    ("Base case", 1.0),
    ("Optimistic (+20%)", 1.2),
    ("Strong (+40%)", 1.4),
)


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _save_break_even_chart(project: Project, results: dict, unit_price: float, daily_orders: float) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    break_even = float(results.get("break_even_daily_orders", 0.0))
    max_x = max(daily_orders * 2.0, break_even * 1.5, 10.0)
    xs = [max_x * i / 100.0 for i in range(101)]
    ys = [calculate_monthly_net_profit(project, x, unit_price) for x in xs]
    predicted_profit = calculate_monthly_net_profit(project, daily_orders, unit_price)

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="steelblue", label="Monthly net profit")
    ax.axhline(0.0, color="gray", linestyle="--", linewidth=1)
    ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even: {break_even:.1f} orders/day")
    ax.scatter([daily_orders], [predicted_profit], color="green", zorder=5,
               label=f"Forecast: {daily_orders:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"{project.name} break-even analysis")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: dict, chart_name: str) -> List[str]:
    unit_price = float(results["avg_item_price"])
    daily_orders = float(results["predicted_daily_orders"])
    payback = float(results.get("payback_period_months", 0.0))
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"- Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add(f"- Project ID: {project.project_id}")
    add("")

    add("## 1. Store Profile")
    add("")
    lines.extend(_table(["Item", "Value"], [
        ("City", project.city),
        ("Region / area", project.area),
        ("Business district type", project.business_circle_type),
        ("Coordinates (lon, lat)", f"{project.longitude:.6f}, {project.latitude:.6f}"),
        ("Platform subsidy rate", f"{project.subsidy_rate * 100:.1f}%"),
        ("Price elasticity coefficient", f"{project.price_elasticity:.2f}"),
        ("Category influence factor", f"{project.category_influence_factor:.2f}"),
    ]))
    add("")
    add("### Category composition")
    add("")
    lines.extend(_table(["Category", "Proportion"],
                        [(name, f"{ratio * 100:.1f}%") for name, ratio in project.categories.items()]))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    lines.extend(_table(["KPI", "Value", "Unit"], [
        ("Average daily order volume", f"{daily_orders:,.2f}", "orders/day"),
        ("Customer unit price (after subsidy)", f"{unit_price:,.2f}", "currency/order"),
        ("Gross profit margin", f"{float(results['gross_profit_margin']):,.2f}", "%"),
        ("Net profit", f"{float(results['net_profit']):,.2f}", "currency/month"),
        ("Payback period",
         "not recovered" if payback >= NEVER_PAYBACK_MONTHS else f"{payback:,.2f}", "months"),
    ]))
    add("")

    add("## 3. Cost Structure")
    add("")
    lines.extend(_table(["Cost item", "Behaviour", "Expense category", "Monthly amount"], [
        (item["name"], item["cost_behavior"], item["expense_category"], f"{item['amount']:,.2f}")
        for item in results.get("cost_breakdown", [])
    ]))
    add("")
    add(f"- Monthly revenue: {float(results.get('monthly_revenue', 0.0)):,.2f}")
    add(f"- Variable cost share of revenue: {float(results.get('variable_cost_pct', 0.0)):.2f}%")
    add(f"- Fixed monthly costs (incl. depreciation): {float(results.get('fixed_monthly_costs', 0.0)):,.2f}")
    add(f"- Ingredient tier: {results.get('tier_description', '')}")
    add("")

    add("## 4. Contribution Margin")
    add("")
    add(f"- Unit contribution per order: {float(results.get('unit_contribution', 0.0)):,.2f}")
    add("")
    lines.extend(_table(["Category", "Unit contribution (weighted)"], [
        (name, f"{value:,.2f}") for name, value in results.get("category_unit_contribution", {}).items()
    ]))
    add("")

    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even average daily orders: {float(results.get('break_even_daily_orders', 0.0)):,.2f}"
        + ("" if results.get("break_even_reachable", True) else " (not reachable under current assumptions)"))
    add(f"- Break-even monthly revenue: {float(results.get('break_even_monthly_revenue', 0.0)):,.2f}")
    add("")
    scenario_rows = []
    for label, multiplier in SCENARIOS:
        orders = daily_orders * multiplier
        profit = calculate_monthly_net_profit(project, orders, unit_price)
        scenario_rows.append((label, f"{orders:,.2f}", f"{orders * unit_price * DAYS_PER_MONTH:,.2f}",
                              f"{profit:,.2f}"))
    lines.extend(_table(["Scenario", "Daily orders", "Monthly revenue", "Monthly net profit"], scenario_rows))
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    lines.extend(_table(["Rank", "Factor (+/-10% shock)", "Net profit swing"], [
        (i + 1, name, f"{impact:,.2f}")
        for i, (name, impact) in enumerate(results.get("sensitivity_analysis", []))
    ]))
    add("")

    add("## 7. Benchmark Comparison")
    add("")
    for line in compare_with_benchmarks(project, results):
        add(f"- {line}")
    add("")

    add("## 8. Validation Notes")
    add("")
    messages = validate_project(project)
    if messages:
        for message in messages:
            add(f"- {message}")
    else:
        add("- All inputs passed range and consistency checks.")
    add("")

    add("## 9. Recommendations")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 10. Forecast Volume Curves")
    add("")
    lines.extend(_table(["Period type", "Mean daily orders", "Days in history"], [
        (period, f"{mean:,.2f}", days)
        for period, mean, days in (
            (p, results.get("daily_orders_by_period", {}).get(p, 0.0),
             8 if p != "holiday" else 6)
            for p in ("weekday", "weekend", "holiday")
        )
    ]))
    add("")
    return lines


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a feasibility report in Markdown and return the path of the .md file.

    The break-even chart is written to EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    unit_price = float(results["avg_item_price"])
    daily_orders = float(results["predicted_daily_orders"])
    chart_path = _save_break_even_chart(project, results, unit_price, daily_orders)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    lines = _build_markdown(project, results, chart_path.name)
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
