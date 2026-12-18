"""Markdown feasibility report generation with matplotlib charts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_NOT_REACHED,
    PAYBACK_NOT_REACHED,
    build_cost_inputs,
    calculate_monthly_economics,
    perform_sensitivity_analysis,
)
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402


def _with_sensitivity(project: Project, analysis_results: dict[str, Any]) -> dict[str, Any]:
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        return dict(analysis_results)
    sensitivity = perform_sensitivity_analysis(project, analysis_results)
    return {**analysis_results, **sensitivity}


def _draw_break_even_chart(project: Project, results: dict[str, Any], path: Path) -> None:
    inputs = build_cost_inputs(project)
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results.get("break_even_daily_orders", BREAK_EVEN_NOT_REACHED))
    upper = max(orders * 2.0, break_even * 1.5 if break_even > 0 else 0.0, 20.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = []
    cost = []
    for x in xs:
        econ = calculate_monthly_economics(price, x, inputs)
        revenue.append(econ["revenue"])
        cost.append(econ["total_cost"])

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Revenue", color="tab:blue")
    ax.plot(xs, cost, label="Total cost", color="tab:orange")
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even ({break_even:.1f} orders/day)")
    ax.axvline(orders, color="green", linestyle=":",
               label=f"Forecast ({orders:.1f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Cost-Volume-Profit Analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_sensitivity_chart(ranking: list[tuple[str, float]], path: Path) -> None:
    names = [name for name, _ in ranking][::-1]
    values = [value for _, value in ranking][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.barh(names, values, color="tab:purple")
    ax.set_xlabel("Monthly net profit swing for a 10% change")
    ax.set_title("Sensitivity Ranking")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _draw_order_curve_chart(curve: list[dict[str, Any]], path: Path) -> None:
    colors = {"weekday": "tab:blue", "weekend": "tab:green", "holiday": "tab:red"}
    fig, ax = plt.subplots(figsize=(9, 4.5))
    xs = list(range(len(curve)))
    ax.plot(xs, [item["orders"] for item in curve], color="gray", alpha=0.6)
    for period, color in colors.items():
        px = [i for i, item in enumerate(curve) if item["period"] == period]
        py = [curve[i]["orders"] for i in px]
        if px:
            ax.scatter(px, py, color=color, label=period, zorder=3)
    ax.set_xticks(xs[::4])
    ax.set_xticklabels([curve[i]["date"][5:] for i in xs[::4]], rotation=45)
    ax.set_xlabel("Forecast date (MM-DD)")
    ax.set_ylabel("Predicted orders")
    ax.set_title("Order Volume Fluctuation Curve")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write a Markdown feasibility report with charts and return the report path."""
    results = _with_sensitivity(project, analysis_results)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    break_even_chart = f"{project.name}_break_even_chart.png"
    sensitivity_chart = f"{project.name}_sensitivity_chart.png"
    curve_chart = f"{project.name}_order_curve_chart.png"

    _draw_break_even_chart(project, results, EVALUATION_DIR / break_even_chart)
    _draw_sensitivity_chart(results["sensitivity_analysis"], EVALUATION_DIR / sensitivity_chart)
    has_curve = bool(results.get("daily_order_curve"))
    if has_curve:
        _draw_order_curve_chart(results["daily_order_curve"], EVALUATION_DIR / curve_chart)

    payback = float(results.get("payback_period_months", PAYBACK_NOT_REACHED))
    payback_text = (
        "Not reached under current assumptions"
        if payback == PAYBACK_NOT_REACHED
        else f"{payback:.1f} months"
    )
    break_even = float(results.get("break_even_daily_orders", BREAK_EVEN_NOT_REACHED))
    break_even_text = (
        "Not reachable at realistic volumes"
        if break_even == BREAK_EVEN_NOT_REACHED
        else f"{break_even:.1f} orders/day"
    )
    ranking = results["sensitivity_analysis"]
    lines: list[str] = [
        f"# Feasibility Analysis Report: {project.name}",
        "",
        f"Generated: {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "## 1. Project Overview",
        "",
        "| Item | Value |",
        "| --- | --- |",
        f"| City | {project.city} |",
        f"| Region | {project.area} |",
        f"| Business district type | {project.business_circle_type} |",
        f"| Coordinates (lon, lat) | {project.longitude:.5f}, {project.latitude:.5f} |",
        f"| Daily passing customers | {project.daily_customers:,.0f} |",
        f"| Initial investment | {_money(project.initial_investment)} |",
        "",
        "Category composition:",
        "",
    ]
    for category, ratio in project.categories.items():
        lines.append(f"- {category}: {ratio:.1%}")

    lines += [
        "",
        "## 2. Key Performance Indicators",
        "",
        "| KPI | Value |",
        "| --- | --- |",
        f"| Average daily orders | {results['predicted_daily_orders']:.1f} |",
        f"| Customer unit price | {_money(results['avg_item_price'])} |",
        f"| Gross profit margin | {results['gross_profit_margin']:.2%} |",
        f"| Net profit (monthly) | {_money(results['net_profit'])} |",
        f"| Payback period | {payback_text} |",
        f"| Monthly revenue | {_money(results['monthly_revenue'])} |",
        f"| Break-even daily orders | {break_even_text} |",
        "",
        "## 3. Cost Structure",
        "",
        "| Category | Cost type | Monthly amount |",
        "| --- | --- | --- |",
    ]
    breakdown = results.get("cost_breakdown", {})
    for kind in ("fixed", "variable"):
        for item, amount in breakdown.get(kind, {}).items():
            lines.append(f"| {item} | {kind} | {_money(amount)} |")
    lines += [
        "",
        f"Contribution per order: {_money(results['contribution_per_order'])}",
        "",
        "## 4. Break-even (Cost-Volume-Profit) Analysis",
        "",
        f"Break-even volume: {break_even_text}.",
        "",
        f"![Break-even chart]({break_even_chart})",
        "",
        "## 5. Sensitivity Ranking",
        "",
        "| Rank | Factor | Monthly net profit swing (+/-10%) |",
        "| --- | --- | --- |",
    ]
    for rank, (factor, value) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {factor} | {_money(value)} |")
    lines += ["", "Key factors affecting profitability (top three):", ""]
    for factor, value in ranking[:3]:
        lines.append(f"- {factor} (impact {_money(value)})")
    lines += ["", f"![Sensitivity chart]({sensitivity_chart})", ""]

    lines += [
        "## 6. Demand Fluctuation",
        "",
        "| Period | Factor relative to average day |",
        "| --- | --- |",
    ]
    for period, factor in results.get("period_factors", {}).items():
        lines.append(f"| {period} | {factor:.3f} |")
    if has_curve:
        lines += ["", f"![Order curve]({curve_chart})"]
    lines += ["", "## 7. Optimization Suggestions", ""]
    for number, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{number}. {suggestion}")
    lines.append("")

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
