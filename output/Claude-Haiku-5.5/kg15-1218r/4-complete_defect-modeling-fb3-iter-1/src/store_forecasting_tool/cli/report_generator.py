"""Feasibility analysis report generation (Markdown) with break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    compute_break_even_scenarios,
    perform_sensitivity_analysis,
)
from ..core.benchmarks import format_metric_value, meets_benchmark  # noqa: E402

EVALUATION_DIR: Path = Path(__file__).resolve().parents[3] / "evaluation"


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return lines


def _status(metric: str, value: float) -> str:
    result = meets_benchmark(metric, value)
    if result is None:
        return "-"
    return "Meets benchmark" if result else "Below benchmark"


def _draw_break_even_chart(
    project: Any,
    scenarios: list[dict[str, Any]],
    predicted_orders: float,
    chart_path: Path,
) -> None:
    finite_break_evens = [
        scenario["break_even_daily_orders"]
        for scenario in scenarios
        if math.isfinite(scenario["break_even_daily_orders"])
    ]
    upper = max([predicted_orders * 2.0, 10.0] + [value * 1.5 for value in finite_break_evens])
    xs = [upper * index / 100.0 for index in range(101)]

    fig, ax = plt.subplots(figsize=(8, 5))
    for scenario in scenarios:
        unit_contribution = scenario["unit_contribution"]
        fixed = scenario["monthly_fixed_costs"]
        ys = [x * DAYS_PER_MONTH * unit_contribution - fixed for x in xs]
        ax.plot(xs, ys, label=scenario["scenario"])
        break_even = scenario["break_even_daily_orders"]
        if math.isfinite(break_even):
            ax.scatter([break_even], [0.0], zorder=5)
    ax.axhline(0.0, color="grey", linewidth=0.8)
    ax.axvline(
        predicted_orders,
        color="red",
        linestyle="--",
        label=f"Forecast ({predicted_orders:.1f} orders/day)",
    )
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)


def _build_markdown(
    project: Any,
    results: dict[str, Any],
    scenarios: list[dict[str, Any]],
    chart_name: str,
    generated_at: datetime,
) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"- Generated at: {generated_at:%Y-%m-%d %H:%M:%S}")
    add("- Source: Satellite Store Business Planning and Forecasting System")
    add("")

    add("## 1. Project Overview")
    add("")
    overview_rows = [
        ["City", project.city],
        ["Region", project.area or "-"],
        ["Business district type", project.business_circle_type or "-"],
        ["Coordinates (latitude, longitude)", f"{project.latitude:.6f}, {project.longitude:.6f}"],
        ["Daily customer flow", f"{project.daily_customers:,.0f}"],
        ["Average item price (list)", f"{project.avg_item_price:,.2f}"],
        ["Platform subsidy rate", f"{project.platform_subsidy_rate:.2%}"],
        ["Price elasticity coefficient", f"{project.price_elasticity_coefficient:.2f}"],
        ["Category influence factor", f"{project.category_influence_factor:.2f}"],
        ["Initial investment", f"{project.initial_investment:,.2f}"],
    ]
    lines.extend(_table(["Item", "Value"], overview_rows))
    add("")
    add("### Category composition")
    add("")
    lines.extend(_table(
        ["Category", "Proportion"],
        [[name, f"{ratio:.2%}"] for name, ratio in project.categories.items()],
    ))
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    payback = results["payback_period_months"]
    payback_text = "Not recovered" if math.isinf(payback) else f"{payback:.1f} months"
    kpi_rows = [
        ["Average daily orders", f"{results['predicted_daily_orders']:.1f}", "-", "-"],
        [
            "Customer unit price (after subsidy)",
            f"{results['avg_item_price']:,.2f}",
            "-",
            "-",
        ],
        [
            "Gross profit margin",
            format_metric_value("gross_profit_margin", results["gross_profit_margin"]),
            format_metric_value("gross_profit_margin", 60.0),
            _status("gross_profit_margin", results["gross_profit_margin"]),
        ],
        ["Net profit (monthly)", f"{results['net_profit']:,.2f}", "-", "-"],
        [
            "Net profit margin",
            format_metric_value("net_profit_margin", results["net_profit_margin"]),
            format_metric_value("net_profit_margin", 10.0),
            _status("net_profit_margin", results["net_profit_margin"]),
        ],
        [
            "Payback period",
            payback_text,
            format_metric_value("payback_period_months", 24.0),
            _status("payback_period_months", payback),
        ],
    ]
    lines.extend(_table(["KPI", "Value", "Industry benchmark", "Status"], kpi_rows))
    add("")

    add("## 3. Cost Structure")
    add("")
    cost_rows = [
        [item["name"], item["behavior"], f"{item['monthly_amount']:,.2f}"]
        for item in results["cost_items"]
    ]
    lines.extend(_table(["Cost item", "Behaviour", "Monthly amount"], cost_rows))
    add("")
    add(f"- Unit variable cost: {results['unit_variable_cost']:,.2f}")
    add(f"- Unit contribution: {results['unit_contribution']:,.2f}")
    add(f"- Monthly revenue: {results['monthly_revenue']:,.2f}")
    add(f"- Monthly fixed costs: {results['monthly_fixed_costs']:,.2f}")
    add(f"- Monthly variable costs: {results['monthly_variable_costs']:,.2f}")
    discounts = results.get("applied_tiered_discounts", {})
    if discounts:
        add("- Applied tiered cost discounts: " + ", ".join(
            f"{target} {rate:.0%}" for target, rate in discounts.items()
        ))
    else:
        add("- Applied tiered cost discounts: none")
    add("")

    add("## 4. Contribution Margin by Category")
    add("")
    contribution_rows = [
        [name, f"{item['proportion']:.2%}", f"{item['unit_contribution']:,.2f}"]
        for name, item in results["contribution_by_category"].items()
    ]
    lines.extend(_table(["Category", "Proportion", "Unit contribution"], contribution_rows))
    add("")

    add("## 5. Break-even Analysis")
    add("")
    be_rows = []
    for scenario in scenarios:
        break_even = scenario["break_even_daily_orders"]
        be_text = "N/A" if math.isinf(break_even) else f"{break_even:.1f}"
        be_rows.append([
            scenario["scenario"],
            f"{scenario['unit_contribution']:,.2f}",
            f"{scenario['monthly_fixed_costs']:,.2f}",
            be_text,
        ])
    lines.extend(_table(
        ["Scenario", "Unit contribution", "Monthly fixed costs", "Break-even orders/day"],
        be_rows,
    ))
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    sensitivity = results.get("sensitivity_analysis", [])
    sensitivity_rows = [
        [str(index), name, f"{impact:,.2f}"]
        for index, (name, impact) in enumerate(sensitivity, start=1)
    ]
    lines.extend(_table(["Rank", "Factor", "Monthly net profit swing (±10%)"], sensitivity_rows))
    add("")

    add("## 7. Suggestions")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Feasibility Conclusion")
    add("")
    feasible = (
        results["net_profit"] > 0
        and math.isfinite(payback)
        and payback <= 36.0
    )
    if feasible:
        add(
            "The project is **feasible** under the current assumptions: monthly net profit is positive "
            f"and the investment is recovered in {payback:.1f} months."
        )
    else:
        add(
            "The project is **not yet feasible** under the current assumptions. Review the suggestions "
            "above and rerun the analysis after adjusting the inputs."
        )
    add("")
    return "\n".join(lines)


def generate_md_report(project: Any, analysis_results: dict[str, Any]) -> str:
    """Write the feasibility report (Markdown) and the break-even chart.

    analysis_results is the analyze_costs_and_profits dict, with or without the
    perform_sensitivity_analysis keys merged in. Missing sensitivity keys are
    computed automatically. Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        extra = perform_sensitivity_analysis(project, results)
        for key, value in extra.items():
            results.setdefault(key, value)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    scenarios = compute_break_even_scenarios(results)
    predicted = float(results["predicted_daily_orders"])
    _draw_break_even_chart(project, scenarios, predicted, chart_path)

    markdown = _build_markdown(
        project,
        results,
        scenarios,
        chart_path.name,
        datetime.now(),
    )
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
