"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import build_break_even_scenarios, perform_sensitivity_analysis  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def format_payback(months: float) -> str:
    """Human-readable payback period."""
    if not math.isfinite(months):
        return "Not recovered"
    return f"{months:.1f} months"


def format_break_even(orders: float) -> str:
    """Human-readable break-even daily order volume."""
    if not math.isfinite(orders):
        return "Not reachable (non-positive unit contribution)"
    return f"{orders:.1f} orders/day"


def _chart_path(project: Project) -> Path:
    return EVALUATION_DIR / f"{project.name}_break_even_chart.png"


def _report_path(project: Project) -> Path:
    return EVALUATION_DIR / f"{project.name}_feasibility_report.md"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _plot_break_even(project: Project, analysis: Dict[str, Any], chart_path: Path) -> None:
    scenarios = analysis.get("break_even_scenarios") or build_break_even_scenarios(analysis)
    volumes = [s["order_volume"] for s in scenarios]
    revenue = [s["total_revenue"] for s in scenarios]
    cost = [s["total_cost"] for s in scenarios]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue, marker="o", label="Total revenue")
    ax.plot(volumes, cost, marker="s", label="Total cost")
    break_even = float(analysis.get("break_even_daily_orders", float("inf")))
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="--", label=f"Break-even ({break_even:.1f} orders/day)")
    predicted = float(analysis.get("predicted_daily_orders", 0.0))
    ax.axvline(predicted, color="green", linestyle=":", label=f"Forecast ({predicted:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and break-even chart (PNG).

    analysis_results may be the analyze_costs_and_profits dict with or without the
    perform_sensitivity_analysis keys merged in. Returns the path of the .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _chart_path(project)
    _plot_break_even(project, results, chart_path)

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("All monetary values are monthly and in CNY unless stated otherwise.")
    lines.append("")

    lines.append("## 1. Store Overview")
    lines.append("")
    lines += _table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lat, lon)", f"{project.latitude}, {project.longitude}"],
            ["Category proportions", ", ".join(f"{k}: {v:.0%}" for k, v in project.categories.items())],
        ],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
            ["Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f}"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.2f}%"],
            ["Monthly net profit", f"{results['net_profit']:,.2f}"],
            ["Payback period", format_payback(float(results["payback_period_months"]))],
            ["Break-even daily orders", format_break_even(float(results["break_even_daily_orders"]))],
        ],
    )
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    unit = results["unit_cost_breakdown"]
    lines += _table(
        ["Variable cost (per order)", "Amount"],
        [[k.replace("_", " ").capitalize(), f"{v:.2f}"] for k, v in unit.items()]
        + [["Unit contribution", f"{results['unit_contribution']:.2f}"]],
    )
    lines.append("")
    fixed = results["fixed_cost_breakdown"]
    lines += _table(
        ["Fixed cost (monthly)", "Amount"],
        [[k.replace("_", " ").capitalize(), f"{v:,.2f}"] for k, v in fixed.items()]
        + [["Total fixed cost", f"{results['monthly_fixed_cost']:,.2f}"]],
    )
    lines.append("")
    lines += _table(
        ["Category", "Unit contribution"],
        [[name, f"{value:.2f}"] for name, value in results.get("category_unit_contribution", {}).items()],
    )
    lines.append("")

    lines.append("## 4. Break-even Analysis")
    lines.append("")
    lines.append(f"![Break-even chart]({chart_path.name})")
    lines.append("")
    lines += _table(
        ["Average daily orders", "Monthly revenue", "Monthly cost", "Monthly profit"],
        [
            [
                f"{s['order_volume']:.1f}",
                f"{s['total_revenue']:,.2f}",
                f"{s['total_cost']:,.2f}",
                f"{s['profit']:,.2f}",
            ]
            for s in results.get("break_even_scenarios", [])
        ],
    )
    lines.append("")

    lines.append("## 5. Sensitivity Ranking (Key Profitability Factors)")
    lines.append("")
    lines.append("Each factor is moved by +/-10%; the swing in monthly net profit is shown.")
    lines.append("")
    lines += _table(
        ["Rank", "Factor", "Net profit swing"],
        [
            [str(i), name, f"{float(value):,.2f}"]
            for i, (name, value) in enumerate(results.get("sensitivity_analysis", []), start=1)
        ],
    )
    lines.append("")

    lines.append("## 6. Improvement Suggestions")
    lines.append("")
    for i, text in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {text}")
    lines.append("")

    report_path = _report_path(project)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
