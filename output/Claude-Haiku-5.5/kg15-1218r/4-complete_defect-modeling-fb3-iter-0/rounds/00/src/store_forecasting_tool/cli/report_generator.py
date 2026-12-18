"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    analyze_costs_and_profits,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.validation import BENCHMARKS  # noqa: E402

__all__ = ["EVALUATION_DIR", "generate_md_report"]


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _payback_text(value: float) -> str:
    if math.isinf(value):
        return "never pays back"
    return f"{value:.1f} months"


def _save_break_even_chart(project, merged: Dict[str, Any]) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    scenarios = merged["break_even_scenarios"]
    xs = [s[0] for s in scenarios]
    ys = [s[1] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, marker="o", label="Monthly net profit")
    ax.axhline(0, color="gray", linestyle="--", linewidth=1)
    current = float(merged["predicted_daily_orders"])
    ax.axvline(current, color="green", linestyle=":", label=f"Forecast {current:.1f} orders/day")
    break_even = float(merged["break_even_daily_orders"])
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="-.", label=f"Break-even {break_even:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit (monetary units)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(alpha=0.3)

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _build_markdown(project, merged: Dict[str, Any], chart_name: str) -> str:
    sensitivity = merged["sensitivity_analysis"]
    suggestions = merged["suggestions"]
    curves = merged.get("time_period_curves", {})
    cost = merged["cost_structure"]
    lines = [
        f"# Feasibility Analysis Report: {project.name}",
        "",
        "## 1. Store Profile",
        "",
        "| Item | Value |",
        "| --- | --- |",
        f"| City | {project.city} |",
        f"| Region | {project.area} |",
        f"| Business district type | {project.business_circle_type} |",
        f"| Location (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |",
        f"| Initial investment | {_money(project.initial_investment)} |",
        "",
        "### Category composition",
        "",
        "| Category | Proportion | Unit contribution |",
        "| --- | --- | --- |",
    ]
    for name, info in merged["category_contributions"].items():
        lines.append(f"| {name} | {info['share']:.2%} | {_money(info['unit_contribution'])} |")

    lines += [
        "",
        "## 2. Key Performance Indicators",
        "",
        "| KPI | Value | Unit |",
        "| --- | --- | --- |",
        f"| Average daily order volume | {merged['predicted_daily_orders']:.1f} | orders/day |",
        f"| Customer unit price | {_money(merged['avg_item_price'])} | monetary units |",
        f"| Gross profit margin | {merged['gross_profit_margin']:.2f} | % |",
        f"| Net profit | {_money(merged['net_profit'])} | monetary units/month |",
        f"| Payback period | {_payback_text(merged['payback_period_months'])} | months |",
        "",
        "## 3. Cost Structure",
        "",
        f"- Monthly revenue: {_money(merged['monthly_revenue'])}",
        f"- Monthly variable costs: {_money(merged['monthly_variable_costs'])}",
        f"  - Ingredients: {_money(cost['variable']['ingredient'])} (bulk discount tier: {merged['ingredient_tier_discount']:.0%})",
        f"  - Packaging: {_money(cost['variable']['packaging'])}",
        f"  - Commission: {_money(cost['variable']['commission'])}",
        f"  - Platform fee: {_money(cost['variable']['platform_fee'])} (delivery subsidy applied: {'yes' if merged['delivery_subsidy_applied'] else 'no'})",
        f"- Monthly fixed costs: {_money(merged['monthly_fixed_costs'])}",
        f"  - Rent: {_money(cost['fixed']['rent'])}",
        f"  - Labor: {_money(cost['fixed']['labor'])}",
        f"  - Marketing: {_money(cost['fixed']['marketing'])}",
        f"  - Equipment depreciation: {_money(cost['fixed']['depreciation'])}",
        f"- Unit contribution: {_money(merged['unit_contribution'])} ({merged['contribution_margin_ratio']:.2%} of price)",
        "",
        "## 4. Break-even Analysis",
        "",
        f"- Break-even daily orders: {_fmt_inf(merged['break_even_daily_orders'])}",
        f"- Break-even monthly revenue: {_fmt_inf(merged['break_even_monthly_revenue'])}",
        "",
        "| Daily orders | Monthly net profit |",
        "| --- | --- |",
    ]
    for volume, profit in merged["break_even_scenarios"]:
        lines.append(f"| {volume:.1f} | {_money(profit)} |")
    lines += ["", f"![Break-even chart]({chart_name})", ""]

    lines += [
        "## 5. Forecast Fluctuation by Period",
        "",
        "| Period | Daily order values | Trend component |",
        "| --- | --- | --- |",
    ]
    for period in ("weekday", "weekend", "holiday"):
        curve = curves.get(period, {})
        values = ", ".join(f"{v:.1f}" for v in curve.get("fluctuationValues", []))
        lines.append(f"| {period} | {values} | {curve.get('stlTrendComponent', 0):.1f} |")

    lines += [
        "",
        "## 6. Sensitivity Ranking",
        "",
        "Impact = absolute change in monthly net profit when the parameter increases by 10%.",
        "",
        "| Rank | Parameter | Impact score |",
        "| --- | --- | --- |",
    ]
    for rank, (name, impact) in enumerate(sensitivity, start=1):
        lines.append(f"| {rank} | {name} | {_money(impact)} |")

    lines += ["", "## 7. Suggestions", ""]
    lines += [f"- {text}" for text in suggestions]

    lines += [
        "",
        "## 8. Industry Benchmarks",
        "",
        "| Metric | Benchmark range |",
        "| --- | --- |",
    ]
    for key, (low, high, description) in BENCHMARKS.items():
        lines.append(f"| {description} | {low:g} - {high:g} |")
    lines.append("")
    return "\n".join(lines)


def _fmt_inf(value: float) -> str:
    if math.isinf(value):
        return "not reachable"
    return f"{value:,.2f}"


def generate_md_report(project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart. Returns the .md path."""
    merged: Dict[str, Any] = dict(analyze_costs_and_profits(project, predict_daily_orders(project)))
    merged.update(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = _save_break_even_chart(project, merged)
    markdown = _build_markdown(project, merged, chart_path.name)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(report_path)
