"""Markdown feasibility report generation with break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..core.validation import BENCHMARKS, benchmark_status  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_payback(value: float) -> str:
    return "Never pays back" if not math.isfinite(value) else f"{value:.1f}"


def _fmt_break_even(value: float) -> str:
    return "Not reachable" if not math.isfinite(value) else f"{value:,.1f}"


def _save_break_even_chart(project: Any, results: Mapping[str, Any], chart_path: Path) -> None:
    price = float(results["avg_item_price"])
    variable_per_order = float(results["variable_cost_per_order"])
    fixed_cost = float(results["monthly_fixed_cost"])
    days = int(results["operating_days"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    candidates = [predicted * 2.0, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.5)
    upper = max(candidates)

    steps = 60
    xs = [upper * i / steps for i in range(steps + 1)]
    revenue = [price * x * days for x in xs]
    cost = [fixed_cost + variable_per_order * x * days for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    ax.axvline(predicted, color="green", linestyle="--",
               label=f"Predicted orders ({predicted:.1f}/day)")
    if math.isfinite(break_even):
        ax.scatter([break_even], [price * break_even * days], color="red", zorder=5,
                   label=f"Break-even ({break_even:.1f}/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _kpi_rows(results: Mapping[str, Any]) -> List[str]:
    rows = [
        "| KPI | Value | Unit | Benchmark | Status |",
        "|---|---|---|---|---|",
    ]
    gross = float(results["gross_profit_margin"])
    rows.append(
        f"| Average daily orders | {float(results['predicted_daily_orders']):.1f} | orders/day | - | - |"
    )
    rows.append(
        f"| Customer unit price (after subsidy) | {float(results['avg_item_price']):.2f} | CNY | - | - |"
    )
    rows.append(
        f"| Gross profit margin | {gross:.1f} | % | {BENCHMARKS['gross_profit_margin'].value:.0f} "
        f"| {benchmark_status('gross_profit_margin', gross)} |"
    )
    rows.append(f"| Net profit | {float(results['net_profit']):,.2f} | CNY/month | - | - |")
    payback = float(results["payback_period_months"])
    rows.append(
        f"| Payback period | {_fmt_payback(payback)} | months | "
        f"{BENCHMARKS['payback_period_months'].value:.0f} | {benchmark_status('payback_period_months', payback)} |"
    )
    return rows


def _cost_rows(results: Mapping[str, Any]) -> List[str]:
    rows = ["| Cost item | Behavior | Monthly amount (CNY) |", "|---|---|---|"]
    for name, amount in results["cost_breakdown"]["variable"].items():
        rows.append(f"| {name.replace('_', ' ').title()} | Variable | {amount:,.2f} |")
    for name, amount in results["cost_breakdown"]["fixed"].items():
        rows.append(f"| {name.replace('_', ' ').title()} | Fixed | {amount:,.2f} |")
    return rows


def _build_markdown(project: Any, results: Mapping[str, Any], chart_name: str) -> str:
    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| City | {project.city} |")
    lines.append(f"| Region | {project.area} |")
    lines.append(f"| Business district type | {project.business_circle_type} |")
    lines.append(f"| Coordinates (lon, lat) | {project.longitude:.6f}, {project.latitude:.6f} |")
    lines.append(f"| Operating days per month | {project.operating_days} |")
    lines.append("")

    lines.append("### Category Composition")
    lines.append("")
    lines.append("| Category | Proportion |")
    lines.append("|---|---|")
    for name, ratio in project.categories.items():
        lines.append(f"| {name} | {ratio:.1%} |")
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(_kpi_rows(results))
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.extend(_cost_rows(results))
    lines.append("")
    lines.append(f"- Monthly revenue: {float(results['monthly_revenue']):,.2f} CNY")
    lines.append(f"- Contribution per order: {float(results['contribution_per_order']):,.2f} CNY")
    lines.append(f"- Contribution margin ratio: {float(results['contribution_margin_ratio']):.1%}")
    lines.append("")
    if results.get("category_unit_contribution"):
        lines.append("### Category Unit Contribution")
        lines.append("")
        lines.append("| Category | Weighted unit contribution (CNY) |")
        lines.append("|---|---|")
        for name, value in results["category_unit_contribution"].items():
            lines.append(f"| {name} | {value:,.2f} |")
        lines.append("")
    if results.get("applied_tiers"):
        lines.append("### Applied Tiered Cost Rules")
        lines.append("")
        for tier in results["applied_tiers"]:
            lines.append(
                f"- {tier['target']}: {tier['discount_rate']:.0%} discount "
                f"(threshold {tier['threshold_value']:,.0f}) {tier['description']}".rstrip()
            )
        lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(f"- Break-even average daily orders: {_fmt_break_even(float(results['break_even_daily_orders']))}")
    lines.append(f"- Break-even monthly revenue: {_fmt_break_even(float(results['break_even_monthly_revenue']))} CNY")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_name})")
    lines.append("")

    if results.get("demand_curves"):
        lines.append("## 5. Demand Fluctuation Curves")
        lines.append("")
        lines.append("| Period | Daily orders (by day in period) |")
        lines.append("|---|---|")
        for period, values in results["demand_curves"].items():
            lines.append(f"| {period.title()} | {', '.join(f'{v:.1f}' for v in values)} |")
        lines.append("")

    lines.append("## 6. Sensitivity Ranking (Key Profitability Factors)")
    lines.append("")
    lines.append("| Rank | Factor | Net profit impact of a 10% change (CNY/month) |")
    lines.append("|---|---|---|")
    for rank, (factor, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        lines.append(f"| {rank} | {factor} | {float(impact):,.2f} |")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: Mapping[str, Any]) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file.
    """
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _save_break_even_chart(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    content = _build_markdown(project, results, chart_path.name)
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
