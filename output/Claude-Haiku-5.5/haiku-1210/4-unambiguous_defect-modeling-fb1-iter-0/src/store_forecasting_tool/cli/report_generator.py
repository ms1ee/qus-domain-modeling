"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BENCHMARKS,
    DAYS_PER_MONTH,
    compute_economics,
    perform_sensitivity_analysis,
)
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _fmt_number(value: float, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "N/A"
    if math.isinf(value):
        return "Not reached"
    return f"{value:,.{digits}f}"


def _fmt_percent(value: float) -> str:
    return f"{value:.1%}"


def _fmt_payback(value: float) -> str:
    if math.isinf(value):
        return "Never (no payback under current assumptions)"
    return f"{value:.1f} months"


def _draw_break_even_chart(project: Project, econ: Dict[str, Any], daily: float) -> Path:
    price = econ["price"]
    unit_var = econ["unit_variable_cost"]
    fixed = econ["monthly_fixed_costs"]
    be = econ["break_even_daily_orders"]

    upper = max(daily * 2.0, 10.0)
    if math.isfinite(be):
        upper = max(upper, be * 1.5)
    xs = np.linspace(0.0, upper, 200)
    revenue = xs * DAYS_PER_MONTH * price
    cost = fixed + xs * DAYS_PER_MONTH * unit_var

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:green")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:red")

    if math.isfinite(be):
        ax.axvline(be, linestyle="--", color="gray", linewidth=1)
        ax.scatter([be], [be * DAYS_PER_MONTH * price], color="black", zorder=5)
        ax.annotate(
            f"Break-even: {be:.0f} orders/day",
            xy=(be, be * DAYS_PER_MONTH * price),
            xytext=(10, -25),
            textcoords="offset points",
        )

    scenarios = [("-20%", 0.8), ("Forecast", 1.0), ("+20%", 1.2)]
    for label, factor in scenarios:
        x = daily * factor
        y = x * DAYS_PER_MONTH * price
        ax.scatter([x], [y], color="tab:blue", zorder=5)
        ax.annotate(f"{label}: {x:.0f}/day", xy=(x, y), xytext=(5, 8), textcoords="offset points")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend(loc="upper left")
    ax.grid(alpha=0.3)
    fig.text(
        0.01,
        0.01,
        "Linear approximation at the current bulk-purchase and delivery subsidy tier.",
        fontsize=8,
    )

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(chart_path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return chart_path


def _render_markdown(
    project: Project,
    results: Dict[str, Any],
    econ: Dict[str, Any],
    chart_file: str,
) -> str:
    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = econ["fixed_cost_breakdown"]
    revenue = econ["monthly_revenue"]
    lines: list = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("| --- | --- |")
    add(f"| City | {project.city or 'N/A'} |")
    add(f"| Region | {project.area or 'N/A'} |")
    add(f"| Business district type | {project.business_circle_type or 'N/A'} |")
    add(f"| Longitude / Latitude | {project.longitude}, {project.latitude} |")
    add(f"| List unit price | {_fmt_number(project.avg_item_price)} |")
    add(f"| Daily passing customer flow | {_fmt_number(project.daily_customers, 0)} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("| --- | --- |")
    add(f"| Average daily order volume | {_fmt_number(daily, 1)} |")
    add(f"| Customer unit price (after platform subsidy) | {_fmt_number(price)} |")
    add(f"| Gross profit margin | {_fmt_percent(econ['gross_profit_margin'])} |")
    add(f"| Monthly net profit | {_fmt_number(econ['net_profit'])} |")
    add(f"| Payback period | {_fmt_payback(econ['payback_period_months'])} |")
    add("")

    add("## 3. Cost Structure")
    add("")
    add("Fixed costs (monthly):")
    add("")
    add("| Cost item | Amount |")
    add("| --- | --- |")
    for key, value in fixed.items():
        add(f"| {key.replace('_', ' ').capitalize()} | {_fmt_number(value)} |")
    add(f"| **Total fixed costs** | **{_fmt_number(econ['monthly_fixed_costs'])}** |")
    add("")
    add("Variable cost ratios (of unit price):")
    add("")
    add("| Cost item | Ratio |")
    add("| --- | --- |")
    add(f"| Ingredients (after bulk discount) | {_fmt_percent(econ['effective_ingredient_ratio'])} |")
    add(f"| Packaging | {_fmt_percent(project.packaging_cost_ratio)} |")
    add(f"| Commission (after delivery subsidy) | {_fmt_percent(econ['effective_commission_rate'])} |")
    add(f"| Platform fee | {_fmt_percent(project.platform_fee_rate)} |")
    add("")
    add(f"- Unit contribution: {_fmt_number(econ['unit_contribution'])}")
    add(f"- Contribution margin ratio: {_fmt_percent(econ['contribution_margin_ratio'])}")
    add(f"- Bulk purchase discount applied: {_fmt_percent(econ['ingredient_discount_rate'])}")
    add(f"- Delivery commission reduction applied: {_fmt_percent(econ['commission_reduction'])}")
    add(f"- Monthly revenue: {_fmt_number(revenue)}")
    add("")

    add("## 4. Break-even Analysis")
    add("")
    be = econ["break_even_daily_orders"]
    add(f"- Break-even daily orders: {_fmt_number(be, 1)}")
    if math.isfinite(be) and daily > 0:
        add(f"- Break-even as share of forecast volume: {be / daily:.1%}")
    add("")
    add(f"![Break-even chart]({chart_file})")
    add("")

    add("## 5. Sensitivity Ranking")
    add("")
    add("| Rank | Factor | Sensitivity score |")
    add("| --- | --- | --- |")
    for rank, (factor, score) in enumerate(results.get("sensitivity_analysis", []), start=1):
        add(f"| {rank} | {factor} | {score:.4f} |")
    add("")
    add("The score is the swing in monthly net profit for a +/-10% change in the factor, "
        "relative to the absolute base net profit.")
    add("")

    add("## 6. Improvement Suggestions")
    add("")
    for idx, text in enumerate(results.get("suggestions", []), start=1):
        add(f"{idx}. {text}")
    add("")

    categories = results.get("category_contributions", [])
    if categories:
        add("## 7. Category Contributions")
        add("")
        add("| Category | Proportion | Price index | Unit price | Unit contribution |")
        add("| --- | --- | --- | --- | --- |")
        for item in categories:
            add(
                f"| {item['category']} | {_fmt_percent(item['proportion'])} | "
                f"{item['price_index']:.2f} | {_fmt_number(item['unit_price'])} | "
                f"{_fmt_number(item['unit_contribution'])} |"
            )
        add("")

    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Generate a Markdown feasibility report and break-even chart.

    analysis_results may be the analyze_costs_and_profits dict with or without the
    perform_sensitivity_analysis keys merged in. Returns the path of the written .md file.
    """
    merged: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in merged or "suggestions" not in merged:
        merged.update(perform_sensitivity_analysis(project, merged))

    daily = float(merged["predicted_daily_orders"])
    price = float(merged["avg_item_price"])
    econ = compute_economics(project, daily, price)

    _draw_break_even_chart(project, econ, daily)
    chart_file = f"{project.name}_break_even_chart.png"

    markdown = _render_markdown(project, merged, econ, chart_file)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
