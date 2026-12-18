"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402
from ..core.validation import BENCHMARKS, validate_project  # noqa: E402

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_money(value: float) -> str:
    return f"{value:,.2f}"


def _fmt_payback(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not within horizon (loss-making)"
    return f"{months:.1f} months"


def _fmt_break_even(value: float, suffix: str) -> str:
    if not math.isfinite(value):
        return "Not reachable (contribution is not positive)"
    return f"{value:,.2f}{suffix}"


def _draw_break_even_chart(project: Project, results: Dict[str, Any], chart_path: Path) -> None:
    price = float(results["avg_item_price"])
    var_per_order = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_costs_total"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_orders_per_day"])

    upper = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 2.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue_line = [x * DAYS_PER_MONTH * price for x in xs]
    cost_line = [fixed + x * DAYS_PER_MONTH * var_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue_line, color="tab:green", label="Monthly revenue")
    ax.plot(xs, cost_line, color="tab:red", label="Monthly total cost")

    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * price],
            color="black",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )

    scenarios = (("-20% orders", 0.8), ("Predicted", 1.0), ("+20% orders", 1.2))
    for label, factor in scenarios:
        x = orders * factor
        ax.scatter([x], [x * DAYS_PER_MONTH * price], s=50, zorder=6, label=f"{label} ({x:.1f}/day)")

    ax.set_xlabel("Average orders per day")
    ax.set_ylabel("Amount per month")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, linestyle=":", alpha=0.6)
    ax.legend(loc="upper left", fontsize=8)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    chart_name: str,
    warnings: List[str],
    errors: List[str],
) -> str:
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    revenue = float(results["monthly_revenue"])
    fixed_total = float(results["monthly_fixed_costs_total"])
    var_per_order = float(results["variable_cost_per_order"])
    break_even = float(results["break_even_orders_per_day"])
    payback = float(results["payback_period_months"])
    net_profit = float(results["net_profit"])
    categories_text = ", ".join(f"{k} {v:.1%}" for k, v in project.categories.items())

    lines: List[str] = []
    add = lines.append
    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"_Generated at {datetime.now():%Y-%m-%d %H:%M:%S}_")
    add("")
    add("## 1. Store Profile")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Region | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude:.5f}, {project.longitude:.5f} |")
    add(f"| Category composition | {categories_text} |")
    add("")
    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {orders:,.1f} |")
    add(f"| Customer unit price | {price:,.2f} |")
    add(f"| Gross profit margin | {float(results['gross_profit_margin']):.1f}% |")
    add(f"| Monthly net profit | {_fmt_money(net_profit)} |")
    add(f"| Payback period | {_fmt_payback(payback)} |")
    add("")
    add("## 3. Order Volume Fluctuation")
    add("")
    add("| Period type | Volume fluctuation (x average) | Expected daily orders |")
    add("|---|---|---|")
    for curve in results.get("demand_curves", []):
        add(
            f"| {curve['period_type']} | {curve['volume_fluctuation']:.3f} | "
            f"{curve['daily_orders']:,.1f} |"
        )
    add("")
    add("## 4. Cost Structure")
    add("")
    add("| Cost item | Type | Monthly amount | Share of revenue |")
    add("|---|---|---|---|")
    for name, value in results["cost_structure"]["fixed"].items():
        share = value / revenue * 100 if revenue > 0 else 0.0
        add(f"| {name} | fixed | {_fmt_money(value)} | {share:.1f}% |")
    for name, value in results["cost_structure"]["variable"].items():
        share = value / revenue * 100 if revenue > 0 else 0.0
        add(f"| {name} | variable | {_fmt_money(value)} | {share:.1f}% |")
    add("")
    add("### Unit contribution by category")
    add("")
    add("| Category | Unit contribution |")
    add("|---|---|")
    for name, value in results["category_unit_contribution"].items():
        add(f"| {name} | {value:,.2f} |")
    add("")
    add("## 5. Break-even Analysis")
    add("")
    add("| Metric | Value |")
    add("|---|---|")
    add(f"| Break-even orders per day | {_fmt_break_even(break_even, '')} |")
    add(f"| Break-even monthly revenue | {_fmt_break_even(float(results['break_even_revenue_monthly']), '')} |")
    add(f"| Current safety margin | {float(results['safety_margin_ratio']):.1%} |")
    add(f"| Monthly fixed costs | {_fmt_money(fixed_total)} |")
    add("")
    add("### Order volume scenarios")
    add("")
    add("| Scenario | Orders per day | Monthly revenue | Monthly net profit |")
    add("|---|---|---|---|")
    for label, factor in (("-20% orders", 0.8), ("Predicted", 1.0), ("+20% orders", 1.2)):
        scenario_orders = orders * factor
        scenario_revenue = scenario_orders * DAYS_PER_MONTH * price
        scenario_profit = scenario_orders * DAYS_PER_MONTH * (price - var_per_order) - fixed_total
        add(
            f"| {label} | {scenario_orders:,.1f} | {_fmt_money(scenario_revenue)} | "
            f"{_fmt_money(scenario_profit)} |"
        )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact is the change in monthly net profit caused by a 10% change in the factor, as a percentage of monthly revenue.")
    add("")
    add("| Rank | Factor | Impact (% of revenue) |")
    add("|---|---|---|")
    for rank, (name, impact) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {name} | {impact:.2f} |")
    add("")
    add("## 7. Recommendations")
    add("")
    for index, text in enumerate(results.get("suggestions", []), start=1):
        add(f"{index}. {text}")
    add("")
    add("## 8. Input Validation Notes")
    add("")
    if not errors and not warnings:
        add("No validation issues found.")
    for message in errors:
        add(f"- ERROR: {message}")
    for message in warnings:
        add(f"- WARNING: {message}")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(project, results, chart_path)

    errors, warnings = validate_project(project)
    content = _build_markdown(project, results, chart_name, warnings, errors)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(content, encoding="utf-8")
    return str(md_path)
