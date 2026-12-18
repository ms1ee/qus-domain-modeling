"""Markdown feasibility report generation with matplotlib charts."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    MAX_BREAK_EVEN_DAILY_ORDERS,
    MAX_PAYBACK_MONTHS,
    SENSITIVITY_LABELS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import WEEKDAY_LABELS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

# <task root>/evaluation/  (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _safe(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]', "_", str(name)).strip()
    return cleaned or "project"


def _fmt(value: float, digits: int = 2) -> str:
    return f"{float(value):,.{digits}f}"


def _plot_break_even(project: Project, results: Dict, path: Path) -> None:
    curve = results.get("break_even_curve", [])
    price = float(results.get("avg_item_price", 0.0))
    daily = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", MAX_BREAK_EVEN_DAILY_ORDERS))

    fig, ax = plt.subplots(figsize=(8, 5))
    if curve:
        xs = [p[0] for p in curve]
        revenue = [p[1] for p in curve]
        total_cost = [p[2] for p in curve]
        profit = [p[3] for p in curve]
        ax.plot(xs, revenue, label="Revenue", color="tab:blue")
        ax.plot(xs, total_cost, label="Total cost", color="tab:orange")
        ax.plot(xs, profit, label="Net profit", color="tab:green", linestyle="--")
    if break_even < MAX_BREAK_EVEN_DAILY_ORDERS:
        ax.axvline(break_even, color="red", linestyle=":", label=f"Break-even: {break_even:.0f} orders/day")
    ax.scatter([daily], [price * daily * 30.0], color="black", zorder=5, label=f"Forecast: {daily:.0f} orders/day")
    ax.axhline(0, color="gray", linewidth=0.8)
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Cost-Volume-Profit (Break-even) Analysis - {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_sensitivity(project: Project, ranking: List, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 5))
    if ranking:
        labels = [SENSITIVITY_LABELS.get(name, name) for name, _ in ranking][::-1]
        values = [float(v) for _, v in ranking][::-1]
        colors = ["tab:green" if v >= 0 else "tab:red" for v in values]
        ax.barh(labels, values, color=colors)
    ax.axvline(0, color="gray", linewidth=0.8)
    ax.set_xlabel("Change in monthly net profit for +10% (CNY)")
    ax.set_title(f"Sensitivity Ranking - {project.name}")
    ax.grid(axis="x", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _plot_fluctuation(project: Project, weekly: List[float], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 4.5))
    labels = list(WEEKDAY_LABELS)[: len(weekly)]
    ax.bar(labels, weekly, color="tab:blue")
    ax.set_ylabel("Forecast orders per day")
    ax.set_title(f"Weekly Order Fluctuation (STL) - {project.name}")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: Dict) -> str:
    """Write a Markdown feasibility report with charts. Returns the path of the .md file."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    safe = _safe(project.name)
    be_name = f"{safe}_break_even_chart.png"
    sens_name = f"{safe}_sensitivity_chart.png"
    fluct_name = f"{safe}_fluctuation_chart.png"
    md_path = EVALUATION_DIR / f"{safe}_feasibility_report.md"

    _plot_break_even(project, results, EVALUATION_DIR / be_name)
    ranking = results.get("sensitivity_analysis", [])
    _plot_sensitivity(project, ranking, EVALUATION_DIR / sens_name)
    weekly = results.get("weekly_orders", [])
    has_fluct = bool(weekly)
    if has_fluct:
        _plot_fluctuation(project, weekly, EVALUATION_DIR / fluct_name)

    revenue = float(results.get("monthly_revenue", 0.0))
    fixed_total = float(results.get("monthly_fixed_cost", 0.0))
    net = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", MAX_PAYBACK_MONTHS))
    payback_text = (
        f">{MAX_PAYBACK_MONTHS:.0f} (does not pay back)" if payback >= MAX_PAYBACK_MONTHS
        else f"{payback:.1f}"
    )
    break_even = float(results.get("break_even_daily_orders", MAX_BREAK_EVEN_DAILY_ORDERS))
    be_text = "not reachable" if break_even >= MAX_BREAK_EVEN_DAILY_ORDERS else f"{break_even:.1f}"
    cost = results.get("cost_structure", {})
    variable = cost.get("variable_per_order", {})
    fixed = cost.get("fixed", results.get("fixed_cost_breakdown", {}))

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| City | {project.city or '-'} |")
    lines.append(f"| Region | {project.area or '-'} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.4f}, {project.latitude:.4f} |")
    lines.append(f"| Category mix | {', '.join(f'{k} {v * 100:.1f}%' for k, v in project.normalized_categories().items()) or '-'} |")
    lines.append(f"| Platform subsidy rate | {project.platform_subsidy_rate * 100:.1f}% |")
    lines.append(f"| Price elasticity | {project.price_elasticity:.2f} |")
    lines.append(f"| Category influence factor | {project.category_influence_factor:.2f} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.append("| KPI | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Average daily orders | {_fmt(results.get('predicted_daily_orders', 0.0), 1)} |")
    lines.append(f"| Customer unit price (after subsidy) | {_fmt(results.get('avg_item_price', 0.0))} CNY |")
    lines.append(f"| Gross profit margin | {_fmt(results.get('gross_profit_margin', 0.0), 1)}% |")
    lines.append(f"| Monthly revenue | {_fmt(revenue)} CNY |")
    lines.append(f"| Monthly net profit | {_fmt(net)} CNY |")
    lines.append(f"| Payback period | {payback_text} months |")
    lines.append(f"| Break-even daily orders | {be_text} |")
    lines.append(f"| Safety margin | {_fmt(results.get('safety_margin_pct', 0.0), 1)}% |")
    lines.append(f"| Feasibility | {'Feasible' if results.get('is_profitable') else 'Not profitable at current inputs'} |")
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### Fixed costs (monthly)")
    lines.append("")
    lines.append("| Item | CNY |")
    lines.append("| --- | --- |")
    for key, label in (("rent", "Rent"), ("labor", "Core personnel salaries"), ("marketing", "Promotion"), ("depreciation", "Equipment depreciation")):
        lines.append(f"| {label} | {_fmt(fixed.get(key, 0.0))} |")
    lines.append(f"| **Total fixed cost** | **{_fmt(fixed_total)}** |")
    lines.append("")
    lines.append("### Variable costs (per order)")
    lines.append("")
    lines.append("| Item | CNY |")
    lines.append("| --- | --- |")
    lines.append(f"| Ingredients | {_fmt(variable.get('ingredient', 0.0))} |")
    lines.append(f"| Packaging | {_fmt(variable.get('packaging', 0.0))} |")
    lines.append(f"| Commission | {_fmt(variable.get('commission', 0.0))} |")
    lines.append(f"| Platform fee | {_fmt(variable.get('platform_fee', 0.0))} |")
    lines.append(f"| Volume rebate (deduction) | -{_fmt(variable.get('volume_rebate', 0.0))} |")
    lines.append(f"| **Variable cost per order** | **{_fmt(results.get('variable_cost_per_order', 0.0))}** |")
    lines.append(f"| Contribution per order | {_fmt(results.get('contribution_per_order', 0.0))} |")
    lines.append("")
    cat_contrib = results.get("unit_contribution_by_category", {})
    if cat_contrib:
        lines.append("### Unit contribution by category")
        lines.append("")
        lines.append("| Category | Unit contribution (CNY) |")
        lines.append("| --- | --- |")
        for key, value in cat_contrib.items():
            lines.append(f"| {key} | {_fmt(value)} |")
        lines.append("")

    lines.append("## 4. Break-even (Cost-Volume-Profit) Analysis")
    lines.append("")
    lines.append(f"Break-even point: **{be_text} orders per day**.")
    lines.append("")
    lines.append(f"![Break-even chart]({be_name})")
    lines.append("")

    lines.append("## 5. Order Volume Fluctuation (STL Decomposition)")
    lines.append("")
    periods = results.get("period_average_orders", {})
    if periods:
        lines.append("| Period | Average orders per day |")
        lines.append("| --- | --- |")
        for key in ("weekday", "weekend", "holiday"):
            if key in periods:
                lines.append(f"| {key.capitalize()} | {_fmt(periods[key], 1)} |")
        lines.append("")
    if has_fluct:
        lines.append(f"![Weekly fluctuation chart]({fluct_name})")
        lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact of a +10% change in each factor on monthly net profit, sorted by degree of impact:")
    lines.append("")
    lines.append("| Rank | Factor | Impact on monthly net profit (CNY) |")
    lines.append("| --- | --- | --- |")
    for rank, (name, impact) in enumerate(ranking, start=1):
        lines.append(f"| {rank} | {SENSITIVITY_LABELS.get(name, name)} | {_fmt(impact)} |")
    lines.append("")
    if ranking:
        lines.append("### Key factors affecting profitability")
        lines.append("")
        for name, impact in ranking[:3]:
            lines.append(f"- **{SENSITIVITY_LABELS.get(name, name)}**: {_fmt(impact)} CNY per +10% change")
        lines.append("")
    lines.append(f"![Sensitivity chart]({sens_name})")
    lines.append("")

    lines.append("## 7. Optimization Suggestions")
    lines.append("")
    for idx, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{idx}. {suggestion}")
    lines.append("")
    lines.append("---")
    lines.append("Generated by the Satellite Store Business Planning and Forecasting System.")
    lines.append("")

    md_path.write_text("\n".join(lines), encoding="utf-8")
    return str(md_path)
