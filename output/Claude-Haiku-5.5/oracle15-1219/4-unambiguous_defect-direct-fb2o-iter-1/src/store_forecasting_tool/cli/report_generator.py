"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NOT_PAID_BACK,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

# <task root>/evaluation/ ; this file is root/src/store_forecasting_tool/cli/report_generator.py
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _draw_break_even_chart(project, analysis: dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    price = float(analysis["customer_unit_price"])
    contribution = float(analysis["contribution_margin_per_order"])
    variable = price - contribution
    fixed = float(analysis["monthly_fixed_cost"])
    predicted = float(analysis["predicted_daily_orders"])
    break_even = float(analysis["break_even_daily_orders"])

    upper = max(predicted * 2.0, break_even * 1.5, 10.0)
    volumes = np.linspace(0.0, upper, 200)
    revenue = volumes * DAYS_PER_MONTH * price
    total_cost = fixed + volumes * DAYS_PER_MONTH * variable

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(volumes, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(volumes, total_cost, color="tab:orange", label="Monthly total cost")
    ax.plot(volumes, np.full_like(volumes, fixed), color="gray", linestyle=":", label="Fixed cost")
    if break_even > 0:
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.scatter([predicted], [predicted * DAYS_PER_MONTH * price], color="green", zorder=5,
               label=f"Forecast: {predicted:.1f} orders/day")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _format_payback(months: float) -> str:
    if months < 0:
        return "Not recovered under current assumptions"
    return f"{months:.1f} months"


def _render_markdown(project, prediction: dict, analysis: dict,
                     errors: list, warnings: list, chart_name: str) -> str:
    lines = []
    add = lines.append

    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"Generated: {datetime.now():%Y-%m-%d %H:%M}")
    add("")

    add("## 1. Project Overview")
    add("")
    add("| Item | Value |")
    add("|---|---|")
    add(f"| City | {project.city} |")
    add(f"| Area | {project.area} |")
    add(f"| Business district type | {project.business_circle_type} |")
    add(f"| Coordinates (lat, lon) | {project.latitude}, {project.longitude} |")
    categories = ", ".join(f"{k} {float(v):.0%}" for k, v in project.categories.items()) or "N/A"
    add(f"| Category composition | {categories} |")
    add("")

    add("## 2. Key Performance Indicators")
    add("")
    add("| KPI | Value |")
    add("|---|---|")
    add(f"| Average daily orders | {analysis['predicted_daily_orders']:.1f} |")
    add(f"| List price (CNY) | {analysis['avg_item_price']:.2f} |")
    add(f"| Customer unit price after subsidy (CNY) | {analysis['customer_unit_price']:.2f} |")
    add(f"| Gross profit margin | {analysis['gross_profit_margin']:.1%} |")
    add(f"| Monthly net profit (CNY) | {analysis['net_profit']:,.2f} |")
    add(f"| Payback period | {_format_payback(analysis['payback_period_months'])} |")
    add(f"| Break-even orders per day | "
        f"{('%.1f' % analysis['break_even_daily_orders']) if analysis['break_even_daily_orders'] > 0 else 'Not reachable'} |")
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add("| Period | Daily orders |")
    add("|---|---|")
    for key, label in (("weekday", "Weekdays (Mon-Fri)"), ("weekend", "Weekends (Sat-Sun)"),
                       ("holiday", "Holidays")):
        add(f"| {label} | {prediction['period_daily_orders'][key]:.1f} |")
    add("")
    add("| Day | Orders |")
    add("|---|---|")
    for day, value in prediction["daily_order_curve"].items():
        add(f"| {day} | {value:.1f} |")
    add("")

    add("## 4. Cost Structure")
    add("")
    add("Fixed monthly costs (CNY):")
    add("")
    add("| Item | Amount |")
    add("|---|---|")
    for key, value in analysis["fixed_cost_breakdown"].items():
        add(f"| {key} | {value:,.2f} |")
    add(f"| **Total fixed** | **{analysis['monthly_fixed_cost']:,.2f}** |")
    add("")
    add("Variable cost per order (CNY):")
    add("")
    add("| Item | Amount |")
    add("|---|---|")
    for key, value in analysis["variable_cost_per_order"].items():
        add(f"| {key} | {value:.2f} |")
    add(f"| **Contribution margin per order** | **{analysis['contribution_margin_per_order']:.2f}** |")
    add("")

    add("## 5. Break-Even Analysis")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("| Rank | Factor | Net profit impact of +/-10% (CNY/month) |")
    add("|---|---|---|")
    ranking = analysis.get("sensitivity_analysis", [])
    for rank, (factor, impact) in enumerate(ranking, start=1):
        add(f"| {rank} | {factor} | {impact:+,.2f} |")
    add("")

    add("## 7. Key Factors Affecting Profitability")
    add("")
    for factor, impact in ranking[:5]:
        direction = "raises" if impact > 0 else "lowers"
        add(f"- **{factor}**: a 10% increase {direction} monthly net profit by about {abs(impact):,.2f} CNY.")
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, text in enumerate(analysis.get("suggestions", []), start=1):
        add(f"{index}. {text}")
    add("")

    add("## 9. Validation Notes")
    add("")
    if not errors and not warnings:
        add("No validation issues found.")
    for message in errors:
        add(f"- ERROR: {message}")
    for message in warnings:
        add(f"- WARNING: {message}")
    add("")
    return "\n".join(lines) + "\n"


def generate_md_report(project, analysis_results) -> str:
    """Write the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file.
    """
    analysis = dict(analysis_results)
    if "sensitivity_analysis" not in analysis or "suggestions" not in analysis:
        analysis.update(perform_sensitivity_analysis(project, analysis))

    prediction = predict_daily_orders(project)
    chart_path = _draw_break_even_chart(project, analysis)
    errors, warnings = validate_project(project)
    markdown = _render_markdown(project, prediction, analysis, errors, warnings, chart_path.name)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
