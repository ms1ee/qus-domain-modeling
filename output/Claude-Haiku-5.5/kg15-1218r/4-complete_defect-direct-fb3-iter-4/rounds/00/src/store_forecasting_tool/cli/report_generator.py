"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..analysis.cost_analyzer import NEVER_PAYBACK_MONTHS, BENCHMARK_PAYBACK_MONTHS  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report"]


def _is_finite_number(value) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not recoverable under current assumptions"
    return f"{months:.1f} months"


def _draw_break_even_chart(project: Project, analysis_results: dict):
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"

    scenarios = analysis_results.get("break_even_scenarios", [])
    xs = [float(o) for o, _ in scenarios]
    ys = [float(p) for _, p in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    if xs:
        ax.plot(xs, ys, marker="o", label="Monthly net profit by order scenario")
    ax.axhline(0.0, color="gray", linestyle="--", label="Profit break-even line")

    break_even = analysis_results.get("break_even_orders_per_day")
    if _is_finite_number(break_even) and float(break_even) > 0:
        ax.axvline(float(break_even), color="red", linestyle=":",
                   label=f"Break-even orders ({float(break_even):.1f}/day)")

    predicted = analysis_results.get("predicted_daily_orders")
    profit = analysis_results.get("net_profit")
    if _is_finite_number(predicted) and _is_finite_number(profit):
        ax.scatter([float(predicted)], [float(profit)], color="green", zorder=5,
                   label=f"Predicted ({float(predicted):.1f}/day)")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _table(headers: list, rows: list) -> list:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _verdict(analysis_results: dict) -> str:
    profit = float(analysis_results.get("net_profit", 0.0))
    payback = float(analysis_results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    if profit <= 0 or payback >= NEVER_PAYBACK_MONTHS:
        return ("NOT RECOMMENDED - the store does not generate positive monthly net profit "
                "under the current assumptions.")
    if payback > BENCHMARK_PAYBACK_MONTHS:
        return (f"CONDITIONALLY FEASIBLE - profitable, but the payback period ({payback:.1f} months) "
                f"exceeds the {BENCHMARK_PAYBACK_MONTHS:.0f}-month benchmark.")
    return (f"FEASIBLE - positive monthly net profit with a payback period of {payback:.1f} months, "
            f"within the {BENCHMARK_PAYBACK_MONTHS:.0f}-month benchmark.")


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _draw_break_even_chart(project, analysis_results)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    r = analysis_results
    lines = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business circle type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{r['predicted_daily_orders']:.2f}"],
            ["Average item price (list, CNY)", f"{r['avg_item_price']:.2f}"],
            ["Customer unit price after subsidy (CNY)", f"{r.get('customer_unit_price', r['avg_item_price']):.2f}"],
            ["Store unit revenue (CNY)", f"{r.get('store_unit_revenue', r['avg_item_price']):.2f}"],
            ["Monthly revenue (CNY)", f"{r['monthly_revenue']:,.2f}"],
            ["Gross profit margin", f"{r['gross_profit_margin']:.2%}"],
            ["Monthly net profit (CNY)", f"{r['net_profit']:,.2f}"],
            ["Payback period", _payback_text(float(r['payback_period_months']))],
        ],
    )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    fixed = r.get("fixed_costs", {})
    fixed_rows = [[k.replace("_", " ").capitalize(), f"{v:,.2f}"] for k, v in fixed.items()]
    fixed_rows.append(["**Total fixed costs (monthly)**", f"{r.get('fixed_costs_total', 0.0):,.2f}"])
    lines += _table(["Fixed cost item", "Monthly amount (CNY)"], fixed_rows)
    lines.append("")
    lines += _table(
        ["Variable cost metric", "Value"],
        [
            ["Variable cost per order (CNY)", f"{r.get('variable_cost_per_order', 0.0):.2f}"],
            ["Contribution per order (CNY)", f"{r.get('contribution_per_order', 0.0):.2f}"],
            ["Monthly variable costs (CNY)", f"{r.get('monthly_variable_costs', 0.0):,.2f}"],
            ["Ingredient bulk discount applied", f"{r.get('ingredient_discount', 0.0):.0%}"],
            ["Delivery subsidy rebate (CNY/month)", f"{r.get('delivery_rebate', 0.0):,.2f}"],
        ],
    )
    lines.append("")

    category_contribution = r.get("category_contribution", {})
    if category_contribution:
        lines.append("### Category unit contribution")
        lines.append("")
        lines += _table(
            ["Category", "Share", "Unit contribution (CNY)"],
            [[c, f"{project.categories.get(c, 0.0):.1%}", f"{v:.2f}"] for c, v in category_contribution.items()],
        )
        lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    be = r.get("break_even_orders_per_day")
    if _is_finite_number(be):
        lines.append(f"Break-even volume: **{float(be):.2f} orders per day**.")
    else:
        lines.append("Break-even volume: **not reachable** (contribution per order is not positive).")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    scenarios = r.get("break_even_scenarios", [])
    if scenarios:
        lines += _table(
            ["Orders per day", "Monthly net profit (CNY)"],
            [[f"{o:.2f}", f"{p:,.2f}"] for o, p in scenarios],
        )
        lines.append("")

    if "sensitivity_analysis" in r:
        lines.append("## 5. Sensitivity Ranking")
        lines.append("")
        lines.append("Change in monthly net profit (%) for a +10% change in each factor, ranked by impact.")
        lines.append("")
        lines += _table(
            ["Rank", "Factor", "Net profit change (%)"],
            [[i + 1, name, f"{change:+.2f}"] for i, (name, change) in enumerate(r["sensitivity_analysis"])],
        )
        lines.append("")

    if "suggestions" in r:
        lines.append("## 6. Suggestions")
        lines.append("")
        for item in r["suggestions"]:
            lines.append(f"- {item}")
        lines.append("")

    lines.append("## 7. Feasibility Verdict")
    lines.append("")
    lines.append(_verdict(r))
    lines.append("")

    content = "\n".join(lines)
    with report_path.open("w", encoding="utf-8") as fh:
        fh.write(content)
    return str(report_path)
