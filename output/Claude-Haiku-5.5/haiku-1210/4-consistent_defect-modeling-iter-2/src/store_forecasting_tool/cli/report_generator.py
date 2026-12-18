"""Feasibility report generation: Markdown (text and tables only) plus a break-even chart."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    BREAK_EVEN_CAP_ORDERS,
    PAYBACK_CAP_MONTHS,
    perform_sensitivity_analysis,
)
from ..core.project_models import DAYS_PER_MONTH, PROJECT_FIELDS, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_MULTIPLIERS: Tuple[float, ...] = (0.6, 0.8, 1.0, 1.2, 1.4)


def _scenario_rows(results: Dict[str, Any]) -> List[Tuple[float, float, float]]:
    """Return (multiplier, daily orders, monthly net profit) for volume scenarios."""
    predicted = float(results["predicted_daily_orders"])
    unit_price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    fixed_daily = float(results["monthly_fixed_costs"]) / DAYS_PER_MONTH
    rows: List[Tuple[float, float, float]] = []
    for multiplier in SCENARIO_MULTIPLIERS:
        orders = predicted * multiplier
        monthly_profit = (orders * (unit_price - variable) - fixed_daily) * DAYS_PER_MONTH
        rows.append((multiplier, orders, monthly_profit))
    return rows


def draw_break_even_chart(project: Project, results: Dict[str, Any]) -> Path:
    """Write the break-even chart to EVALUATION_DIR/<name>_break_even_chart.png."""
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    unit_price = float(results["customer_unit_price"])
    variable = float(results["variable_cost_per_order"])
    fixed_daily = float(results["monthly_fixed_costs"]) / DAYS_PER_MONTH
    break_even = float(results["break_even_daily_orders"])
    predicted = float(results["predicted_daily_orders"])

    x_max = max(
        predicted * 1.6,
        break_even * 1.2 if break_even < BREAK_EVEN_CAP_ORDERS else 0.0,
        10.0,
    )
    xs = [x_max * i / 100.0 for i in range(101)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    ax1.plot(xs, [x * unit_price for x in xs], label="Daily revenue")
    ax1.plot(xs, [fixed_daily + x * variable for x in xs], label="Daily total cost")
    if break_even < BREAK_EVEN_CAP_ORDERS:
        ax1.scatter(
            [break_even],
            [break_even * unit_price],
            color="red",
            zorder=5,
            label=f"Break-even: {break_even:.1f} orders/day",
        )
    ax1.axvline(predicted, linestyle="--", color="gray", label=f"Forecast: {predicted:.1f} orders/day")
    ax1.set_xlabel("Daily orders")
    ax1.set_ylabel("Daily amount")
    ax1.set_title("Break-even analysis")
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    rows = _scenario_rows(results)
    labels = [f"{multiplier:.0%}" for multiplier, _, _ in rows]
    profits = [profit for _, _, profit in rows]
    colors = ["tab:green" if profit >= 0 else "tab:red" for profit in profits]
    ax2.bar(labels, profits, color=colors)
    ax2.axhline(0.0, color="black", linewidth=0.8)
    ax2.set_xlabel("Order volume scenario (% of forecast)")
    ax2.set_ylabel("Monthly net profit")
    ax2.set_title("Profit under volume scenarios")
    ax2.grid(True, axis="y", alpha=0.3)

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _ranks(sensitivity: Sequence[Tuple[str, float]]) -> List[int]:
    order = sorted(range(len(sensitivity)), key=lambda i: -sensitivity[i][1])
    ranks = [0] * len(sensitivity)
    for position, index in enumerate(order, start=1):
        ranks[index] = position
    return ranks


def _profile_value(project: Project, field_name: str) -> str:
    value = getattr(project, field_name)
    if field_name == "categories":
        return ", ".join(f"{name}: {ratio:.1%}" for name, ratio in value.items())
    if isinstance(value, float):
        return f"{value:,.4f}" if abs(value) < 10 else f"{value:,.2f}"
    return str(value)


def generate_md_report(project: Project, analysis_results: Dict[str, Any]) -> str:
    """Write the feasibility report as Markdown and return the written file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    sensitivity = [(str(name), float(value)) for name, value in results["sensitivity_analysis"]]
    ranks = _ranks(sensitivity)
    draw_break_even_chart(project, results)

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    profile_fields = [f for f in PROJECT_FIELDS]
    lines += _table(
        ["Parameter", "Value"],
        [(f, _profile_value(project, f)) for f in profile_fields],
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    if results.get("payback_achievable", True):
        payback_text = f"{float(results['payback_period_months']):.1f}"
    else:
        payback_text = f"Not recovered (cap {PAYBACK_CAP_MONTHS:.0f} months)"
    lines += _table(
        ["KPI", "Value"],
        [
            ("Average daily order volume", f"{float(results['predicted_daily_orders']):.1f} orders"),
            ("Customer unit price", f"{float(results['customer_unit_price']):.2f}"),
            ("Gross profit margin", f"{float(results['gross_profit_margin']):.2%}"),
            ("Net profit (monthly)", f"{float(results['net_profit']):,.2f}"),
            ("Payback period (months)", payback_text),
        ],
    )
    lines.append("")

    lines.append("## 3. Demand Forecast Chain")
    lines.append("")
    lines += _table(
        ["Stage", "Value"],
        [
            ("Location factor", f"{float(results['location_factor']):.2f}"),
            ("Exposure rate", f"{float(results['exposure_rate']):.2%}"),
            ("Exposed customers per day", f"{float(results['exposed_customers']):.1f}"),
            ("Category match", f"{float(results['category_match']):.3f}"),
            ("In-store conversion rate", f"{float(results['in_store_conversion_rate']):.2%}"),
            ("Order conversion rate", f"{float(results['order_conversion_rate']):.2%}"),
            ("Platform subsidy rate", f"{float(results['subsidy_rate']):.2%}"),
            ("Price elasticity coefficient", f"{float(results['price_elasticity']):.2f}"),
            ("Category influence factor", f"{float(results['category_influence_factor']):.2f}"),
        ],
    )
    lines.append("")
    periods = results["time_period_averages"]
    lines += _table(
        ["Time period", "Average daily orders"],
        [
            ("Weekday", f"{float(periods['weekday']):.1f}"),
            ("Weekend", f"{float(periods['weekend']):.1f}"),
            ("Holiday", f"{float(periods['holiday']):.1f}"),
        ],
    )
    lines.append("")

    lines.append("## 4. Cost Structure")
    lines.append("")
    structure = results["cost_structure"]
    lines += _table(
        ["Monthly fixed cost item", "Amount"],
        [(k.capitalize(), f"{float(v):,.2f}") for k, v in structure["fixed_monthly"].items()]
        + [("Total fixed costs", f"{float(results['monthly_fixed_costs']):,.2f}")],
    )
    lines.append("")
    lines += _table(
        ["Variable cost item (per order)", "Amount"],
        [(k.replace("_", " ").capitalize(), f"{float(v):,.2f}") for k, v in structure["variable_per_order"].items()]
        + [("Total variable cost per order", f"{float(results['variable_cost_per_order']):,.2f}")],
    )
    lines.append("")
    lines += _table(
        ["Contribution analysis", "Value"],
        [
            ("Contribution per order", f"{float(results['contribution_per_order']):,.2f}"),
            ("Contribution margin rate", f"{float(results['contribution_margin_rate']):.2%}"),
            ("Labor cost ratio (of revenue)", f"{float(results['labor_cost_ratio']):.2%}"),
            ("Rent cost ratio (of revenue)", f"{float(results['rent_cost_ratio']):.2%}"),
            ("Ingredient bulk discount rate", f"{float(results['ingredient_discount_rate']):.2%}"),
            ("Platform delivery subsidy rate", f"{float(results['platform_discount_rate']):.2%}"),
        ],
    )
    lines.append("")
    category_rows = [
        (name, f"{info['proportion']:.1%}", f"{info['unit_contribution']:,.2f}", f"{info['margin_rate']:.2%}")
        for name, info in results["category_contribution"].items()
    ]
    lines += _table(["Category", "Share", "Unit contribution", "Margin rate"], category_rows)
    lines.append("")

    lines.append("## 5. Break-Even Analysis")
    lines.append("")
    be_orders = float(results["break_even_daily_orders"])
    lines += _table(
        ["Break-even metric", "Value"],
        [
            ("Break-even daily orders", f"{be_orders:,.1f}"),
            ("Break-even daily revenue", f"{float(results['break_even_daily_revenue']):,.2f}"),
            ("Break-even monthly revenue", f"{float(results['break_even_monthly_revenue']):,.2f}"),
            ("Margin of safety", f"{float(results['margin_of_safety']):.2%}"),
        ],
    )
    lines.append("")
    lines += _table(
        ["Volume scenario", "Daily orders", "Monthly net profit"],
        [
            (f"{multiplier:.0%} of forecast", f"{orders:,.1f}", f"{profit:,.2f}")
            for multiplier, orders, profit in _scenario_rows(results)
        ],
    )
    lines.append("")
    lines.append(
        "Scenario profits hold the variable cost per order constant at the forecast level."
    )
    lines.append("")

    lines.append("## 6. Sensitivity Analysis")
    lines.append("")
    lines.append(
        "Each parameter is varied by +/-10% and the swing in monthly net profit is measured. "
        "Rows are listed in parameter entry order; the rank column orders them by impact."
    )
    lines.append("")
    lines += _table(
        ["Entry order", "Parameter", "Profit swing (monthly)", "Impact rank"],
        [
            (index, name, f"{impact:,.2f}", ranks[index - 1])
            for index, (name, impact) in enumerate(sensitivity, start=1)
        ],
    )
    lines.append("")
    top = sorted(sensitivity, key=lambda pair: -pair[1])[:3]
    lines.append("Top 3 key factors affecting profitability:")
    lines.append("")
    for position, (name, impact) in enumerate(top, start=1):
        lines.append(f"{position}. {name} (profit swing {impact:,.2f})")
    lines.append("")

    lines.append("## 7. Improvement Suggestions")
    lines.append("")
    for position, suggestion in enumerate(results["suggestions"], start=1):
        lines.append(f"{position}. {suggestion}")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
