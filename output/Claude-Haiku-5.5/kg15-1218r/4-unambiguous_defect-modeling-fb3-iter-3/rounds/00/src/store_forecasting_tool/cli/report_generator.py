"""Markdown feasibility report generation with a break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import DAYS_PER_MONTH, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _is_finite(value: object) -> bool:
    return value is not None and math.isfinite(float(value))


def _format_payback(months: float) -> str:
    if not _is_finite(months):
        return "Never pays back under current assumptions"
    return f"{months:.1f} months"


def _format_orders(orders: float) -> str:
    return f"{orders:.1f}" if _is_finite(orders) else "N/A"


def _draw_break_even_chart(project: Project, analysis: dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    price = float(analysis["avg_item_price"])
    orders = float(analysis["predicted_daily_orders"])
    fixed = float(analysis["monthly_fixed_costs"])
    contribution_ratio = float(analysis["contribution_margin_ratio"])
    break_even_orders = float(analysis["break_even_daily_orders"])
    break_even_revenue = float(analysis["break_even_monthly_revenue"])

    finite_be = break_even_orders if _is_finite(break_even_orders) else 0.0
    x_max = max(orders * 2.0, finite_be * 1.5, 10.0)
    x = np.linspace(0.0, x_max, 200)
    revenue = x * DAYS_PER_MONTH * price
    total_cost = fixed + (1.0 - contribution_ratio) * revenue

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(x, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(x, total_cost, label="Total cost (fixed + variable)", color="tab:orange")
    if _is_finite(break_even_orders) and _is_finite(break_even_revenue):
        ax.scatter(
            [break_even_orders],
            [break_even_revenue],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even_orders:.0f} orders/day)",
        )
    ax.axvline(orders, linestyle="--", color="gray", label=f"Forecast ({orders:.0f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (currency units)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(
    project: Project,
    analysis: dict,
    sensitivity: list,
    suggestions: list[str],
    chart_name: str,
) -> str:
    lines: list[str] = []
    lines.append(f"# Store Feasibility Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    lines.append(f"| Initial investment | {project.initial_investment:,.0f} |")
    lines.append("")

    lines.append("### Category composition")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("| --- | --- |")
    for category, ratio in project.categories.items():
        lines.append(f"| {category} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Indicator | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price | {analysis['avg_item_price']:.2f} |")
    lines.append(f"| Gross profit margin | {analysis['gross_profit_margin']:.1f}% |")
    lines.append(f"| Monthly net profit | {analysis['net_profit']:,.0f} |")
    lines.append(f"| Payback period | {_format_payback(analysis['payback_period_months'])} |")
    lines.append(f"| Break-even daily orders | {_format_orders(analysis['break_even_daily_orders'])} |")
    lines.append(f"| Unit contribution | {analysis['unit_contribution']:.2f} |")
    lines.append(f"| Contribution margin ratio | {analysis['contribution_margin_ratio']:.1%} |")
    lines.append("")

    lines.append("## 3. Cost Structure (monthly)")
    lines.append("")
    lines.append("| Cost item | Type | Amount |")
    lines.append("| --- | --- | --- |")
    for key, value in analysis["variable_costs"].items():
        lines.append(f"| {key.replace('_', ' ').title()} | Variable | {value:,.0f} |")
    for key, value in analysis["fixed_costs"].items():
        lines.append(f"| {key.replace('_', ' ').title()} | Fixed | {value:,.0f} |")
    lines.append("")
    if analysis.get("applied_cost_tiers"):
        lines.append("Applied tiered cost rules:")
        lines.append("")
        for tier in analysis["applied_cost_tiers"]:
            lines.append(f"- {tier}")
        lines.append("")

    lines.append("## 4. Benchmark Comparison")
    lines.append("")
    lines.append("| Metric | Actual | Benchmark | Status |")
    lines.append("| --- | --- | --- | --- |")
    for metric, item in analysis["benchmark_comparison"].items():
        actual = item["actual"]
        actual_text = f"{actual:.1f}" if _is_finite(actual) else "N/A"
        lines.append(
            f"| {metric.replace('_', ' ')} | {actual_text} | {item['benchmark']:.1f} | {item['status']} |"
        )
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")
    lines.append(
        f"Break-even requires about {_format_orders(analysis['break_even_daily_orders'])} orders per day "
        f"(monthly revenue of {analysis['break_even_monthly_revenue']:,.0f})."
        if _is_finite(analysis["break_even_monthly_revenue"])
        else "Break-even cannot be reached because the contribution margin is not positive."
    )
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Monthly net profit change for a 10% increase in each factor (ranked by impact):")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (factor, score) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {factor} | {score:,.0f} |")
    lines.append("")

    lines.append("## 7. Order Volume Curves (STL decomposition)")
    lines.append("")
    for curve in analysis.get("volume_curves", []):
        labels = curve.get("labels", [])
        values = curve.get("values", [])
        lines.append(f"### {curve['period_type'].title()}")
        lines.append("")
        lines.append("| Period | Forecast orders/day |")
        lines.append("| --- | --- |")
        for label, value in zip(labels, values):
            lines.append(f"| {label} | {value:.1f} |")
        lines.append("")

    lines.append("## 8. Improvement Recommendations")
    lines.append("")
    for index, suggestion in enumerate(suggestions, start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally merged
    with the output of ``perform_sensitivity_analysis``. The chart is written to
    ``EVALUATION_DIR / f"{project.name}_break_even_chart.png"``.

    Returns the path of the written Markdown file as a string.
    """
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        sensitivity = list(analysis_results["sensitivity_analysis"])
        suggestions = list(analysis_results["suggestions"])
    else:
        result = perform_sensitivity_analysis(project, analysis_results)
        sensitivity = result["sensitivity_analysis"]
        suggestions = result["suggestions"]

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _draw_break_even_chart(project, analysis_results)

    markdown = _build_markdown(
        project=project,
        analysis=analysis_results,
        sensitivity=sensitivity,
        suggestions=suggestions,
        chart_name=chart_path.name,
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
