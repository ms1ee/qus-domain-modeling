"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYS_BACK_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project, normalize_categories  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _render_break_even_chart(project: Project, analysis_results: dict, output_path: Path) -> Path:
    """Draw monthly revenue vs. total cost against daily order volume."""
    orders = float(analysis_results["predicted_daily_orders"])
    price = float(analysis_results["avg_item_price"])
    fixed = float(analysis_results["monthly_fixed_cost"])
    var_unit = float(analysis_results["variable_cost_per_order"])
    break_even = float(analysis_results["break_even_daily_orders"])
    reachable = break_even < NEVER_PAYS_BACK_MONTHS

    x_max = max(orders, break_even if reachable else 0.0) * 1.6
    if x_max <= 0:
        x_max = 100.0
    xs = np.linspace(0.0, x_max, 200)
    revenue = xs * price * DAYS_PER_MONTH
    total_cost = fixed + xs * var_unit * DAYS_PER_MONTH

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(xs, total_cost, color="tab:orange", label="Monthly total cost")
    if reachable:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even ~ {break_even:.0f} orders/day")
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH], color="red", zorder=5)
    ax.axvline(orders, color="green", linestyle=":",
               label=f"Forecast ~ {orders:.0f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)
    return output_path


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_payback(months: float) -> str:
    if months >= NEVER_PAYS_BACK_MONTHS:
        return "Never pays back within the model horizon"
    return f"{months:.1f} months"


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart.

    analysis_results may include the sensitivity keys ("suggestions",
    "sensitivity_analysis"); if absent they are computed here.
    Returns the path of the written .md file as a string.
    """
    if "suggestions" in analysis_results and "sensitivity_analysis" in analysis_results:
        merged = dict(analysis_results)
    else:
        sensitivity = perform_sensitivity_analysis(project, analysis_results)
        merged = {**analysis_results, **sensitivity}

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _render_break_even_chart(project, merged, chart_path)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    break_even = merged["break_even_daily_orders"]
    be_text = (f"{break_even:.1f} orders/day" if break_even < NEVER_PAYS_BACK_MONTHS
               else "Not reachable (contribution per order is not positive)")

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city or '-'} |")
    lines.append(f"| Region | {project.area or '-'} |")
    lines.append(f"| Business district type | {project.business_circle_type or '-'} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |")
    lines.append(f"| Average item price | {_fmt_money(project.avg_item_price)} |")
    lines.append(f"| Initial investment | {_fmt_money(project.initial_investment)} |")
    lines.append("")
    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Share |")
    lines.append("| --- | --- |")
    for name, share in normalize_categories(project.categories).items():
        lines.append(f"| {name} | {share * 100:.1f}% |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily order volume | {merged['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price (after subsidy) | {_fmt_money(merged['avg_item_price'])} |")
    lines.append(f"| Gross profit margin | {merged['gross_profit_margin'] * 100:.2f}% |")
    lines.append(f"| Monthly net profit | {_fmt_money(merged['net_profit'])} |")
    lines.append(f"| Payback period | {_fmt_payback(merged['payback_period_months'])} |")
    lines.append(f"| Monthly revenue | {_fmt_money(merged['monthly_revenue'])} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Type | Item | Monthly amount |")
    lines.append("| --- | --- | --- |")
    for item, value in merged["cost_breakdown"]["fixed"].items():
        lines.append(f"| Fixed | {item} | {_fmt_money(value)} |")
    for item, value in merged["cost_breakdown"]["variable"].items():
        lines.append(f"| Variable | {item} | {_fmt_money(value)} |")
    lines.append("")
    lines.append(f"- Unit contribution per order: {_fmt_money(merged['unit_contribution'])} "
                 f"({merged['contribution_margin_ratio'] * 100:.1f}% of price)")
    lines.append("")

    lines.append("### Category contribution")
    lines.append("")
    lines.append("| Category | Orders/day | Unit contribution | Monthly contribution |")
    lines.append("| --- | --- | --- | --- |")
    for name, info in merged["category_contribution"].items():
        lines.append(f"| {name} | {info['orders_per_day']:.1f} | "
                     f"{_fmt_money(info['unit_contribution'])} | {_fmt_money(info['monthly_contribution'])} |")
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even daily orders: **{be_text}**")
    lines.append(f"- Monthly fixed cost: {_fmt_money(merged['monthly_fixed_cost'])}")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")

    lines.append("## 5. Sensitivity Ranking")
    lines.append("")
    lines.append("Change in monthly net profit caused by a +10% change in each factor "
                 "(sorted by absolute impact):")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, impact) in enumerate(merged["sensitivity_analysis"], start=1):
        lines.append(f"| {rank} | {factor} | {_fmt_money(impact)} |")
    lines.append("")

    lines.append("## 6. Optimisation Suggestions")
    lines.append("")
    for suggestion in merged["suggestions"]:
        lines.append(f"- {suggestion}")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
