"""Markdown feasibility report and break-even (CVP) chart generation."""

from __future__ import annotations

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MONTH_DAYS,
    calculate_monthly_breakdown,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validators import check_benchmarks  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe_stem(name: str) -> str:
    text = str(name)
    for ch in ('/', '\\', ':', '*', '?', '"', '<', '>', '|'):
        text = text.replace(ch, "_")
    return text.strip() or "project"


def _fmt_payback(months: float) -> str:
    if months is None or not math.isfinite(months):
        return "Never (store does not pay back under current assumptions)"
    return f"{months:.1f} months"


def _fmt_orders(value: float) -> str:
    return f"{value:.1f}" if math.isfinite(value) else "n/a"


def _plot_break_even(project: Project, analysis: dict, path: Path) -> None:
    orders = float(analysis["predicted_daily_orders"])
    price = float(analysis["avg_item_price"])
    bd = calculate_monthly_breakdown(project, orders, price)
    var_rate = bd["variable_rate"]
    fixed = bd["monthly_fixed_costs"]
    be = bd["break_even_daily_orders"]

    candidates = [orders * 2.0, 100.0]
    if math.isfinite(be):
        candidates.append(be * 1.5)
    max_orders = max(candidates)
    xs = [max_orders * i / 100.0 for i in range(101)]
    revenue = [x * MONTH_DAYS * price for x in xs]
    total_cost = [fixed + r * var_rate for r in revenue]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, total_cost, label="Total cost", color="tab:orange")
    ax.axhline(fixed, linestyle="--", color="gray", label="Fixed costs")
    ax.scatter([orders], [orders * MONTH_DAYS * price], color="green", zorder=5,
               label="Current forecast")
    if math.isfinite(be):
        ax.scatter([be], [be * MONTH_DAYS * price], color="red", marker="x", s=80, zorder=5,
                   label=f"Break-even ({be:.0f} orders/day)")
    ax.set_title(f"Break-even (CVP) Analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(sensitivity: list, path: Path, project_name: str) -> None:
    labels = [item[0] for item in sensitivity][::-1]
    values = [item[1] for item in sensitivity][::-1]
    colors = ["tab:green" if v >= 0 else "tab:red" for v in values]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(labels, values, color=colors)
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_title(f"Sensitivity of Monthly Net Profit (+10% change): {project_name}")
    ax.set_xlabel("Change in monthly net profit")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility analysis report (Markdown) and charts.

    Returns the path of the written .md file as a string.
    """
    analysis = dict(analysis_results)
    if "suggestions" not in analysis or "sensitivity_analysis" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(project.name)
    break_even_name = f"{stem}_break_even_chart.png"
    sensitivity_name = f"{stem}_sensitivity_chart.png"
    md_path = EVALUATION_DIR / f"{stem}_feasibility_report.md"

    orders = float(analysis["predicted_daily_orders"])
    price = float(analysis["avg_item_price"])
    bd = calculate_monthly_breakdown(project, orders, price)
    prediction = predict_daily_orders(project)
    sensitivity = analysis["sensitivity_analysis"]
    suggestions = analysis["suggestions"]

    _plot_break_even(project, analysis, EVALUATION_DIR / break_even_name)
    _plot_sensitivity(sensitivity, EVALUATION_DIR / sensitivity_name, project.name)

    lines = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Project Overview")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    lines.append(f"| Menu categories | " + ", ".join(
        f"{k} {v:.0%}" for k, v in project.categories.items()) + " |")
    lines.append(f"| Initial investment | {project.initial_investment:,.2f} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {orders:.1f} |")
    lines.append(f"| Weekday average daily orders | {prediction['weekday_daily_orders']:.1f} |")
    lines.append(f"| Weekend average daily orders | {prediction['weekend_daily_orders']:.1f} |")
    lines.append(f"| Holiday daily orders | {prediction['holiday_daily_orders']:.1f} |")
    lines.append(f"| Customer unit price | {price:.2f} |")
    lines.append(f"| Gross profit margin | {analysis['gross_profit_margin']:.1%} |")
    lines.append(f"| Monthly net profit | {analysis['net_profit']:,.2f} |")
    lines.append(f"| Payback period | {_fmt_payback(analysis['payback_period_months'])} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("| Cost item | Type | Monthly amount |")
    lines.append("| --- | --- | --- |")
    for key, value in bd["variable_costs"].items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | Variable | {value:,.2f} |")
    for key, value in bd["fixed_costs"].items():
        lines.append(f"| {key.replace('_', ' ').capitalize()} | Fixed | {value:,.2f} |")
    lines.append("")
    lines.append(f"- Monthly revenue: {bd['monthly_revenue']:,.2f}")
    lines.append(f"- Contribution per order: {bd['contribution_per_order']:.2f}")
    lines.append(f"- Ingredient bulk discount applied: {bd['ingredient_discount_rate']:.0%}")
    lines.append(f"- Delivery subsidy rebate applied: {bd['delivery_rebate_rate']:.0%}")
    lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {_fmt_orders(bd['break_even_daily_orders'])}")
    lines.append(f"- Current forecast daily orders: {orders:.1f}")
    lines.append("")
    lines.append(f"![Break-even chart]({break_even_name})")
    lines.append("")

    lines.append("## 5. Sensitivity Analysis")
    lines.append("")
    lines.append("Impact of a +10% change in each factor on monthly net profit, ranked by magnitude.")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit |")
    lines.append("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {name} | {impact:+,.2f} |")
    lines.append("")
    lines.append("Key factors affecting profitability:")
    lines.append("")
    for name, impact in sensitivity[:3]:
        lines.append(f"- **{name}**: a 10% change moves monthly net profit by {impact:+,.2f}")
    lines.append("")
    lines.append(f"![Sensitivity chart]({sensitivity_name})")
    lines.append("")

    lines.append("## 6. Order Volume Fluctuation Curve")
    lines.append("")
    lines.append("| Day | Forecast daily orders |")
    lines.append("| --- | --- |")
    for label, value in prediction["weekly_curve"].items():
        lines.append(f"| {label} | {value:.1f} |")
    lines.append("")

    lines.append("## 7. Benchmark Check")
    lines.append("")
    benchmarks = check_benchmarks(project)
    if benchmarks:
        lines.extend(f"- {msg}" for msg in benchmarks)
    else:
        lines.append("- All critical metrics are within industry benchmark ranges.")
    lines.append("")

    lines.append("## 8. Optimization Suggestions")
    lines.append("")
    for idx, text in enumerate(suggestions, start=1):
        lines.append(f"{idx}. {text}")
    lines.append("")

    content = "\n".join(lines)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
