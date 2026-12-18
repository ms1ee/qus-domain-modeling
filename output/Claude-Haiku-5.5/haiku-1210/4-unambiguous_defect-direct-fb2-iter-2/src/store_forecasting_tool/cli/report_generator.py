"""Markdown feasibility reports and PNG charts for store projects."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..analysis.prediction_engine import WEEKDAY_LABELS  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

FACTOR_LABELS = {
    "daily_customers": "Daily exposure customers",
    "conversion_rate": "In-store conversion rate",
    "avg_item_price": "Average item price",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Platform commission rate",
    "platform_fee_rate": "Platform service fee rate",
    "subsidy_rate": "Platform subsidy rate",
}


def generate_md_report(project: Project, analysis_results: dict[str, Any]) -> str:
    """Write a Markdown feasibility report and its charts.

    Args:
        project: the store project.
        analysis_results: the analyze_costs_and_profits dict, with or without the
            perform_sensitivity_analysis keys merged in.

    Returns:
        The path (string) of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    break_even_path = _plot_break_even_chart(project, results)
    sensitivity_path = _plot_sensitivity_chart(project, results)

    markdown = _build_markdown(project, results, break_even_path.name, sensitivity_path.name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)


def _plot_break_even_chart(project: Project, results: dict[str, Any]) -> Path:
    price = float(results["avg_item_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_cost"])
    orders = float(results["monthly_orders"])
    break_even = float(results["break_even_monthly_orders"])

    candidates = [1000.0, orders * 1.6]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.6)
    upper = max(candidates)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [x * price for x in xs]
    total_cost = [fixed + x * variable for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Revenue")
    ax.plot(xs, total_cost, color="tab:orange", label="Total cost")
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:,.0f} orders/month")
        ax.scatter([break_even], [break_even * price], color="red", zorder=5)
    ax.scatter([orders], [orders * price], color="green", zorder=5,
               label=f"Forecast: {orders:,.0f} orders/month")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Monthly orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _plot_sensitivity_chart(project: Project, results: dict[str, Any]) -> Path:
    items = list(results.get("sensitivity_analysis", []))
    fig, ax = plt.subplots(figsize=(8, 5))
    if items:
        labels = [FACTOR_LABELS.get(str(name), str(name)) for name, _ in items][::-1]
        values = [float(value) for _, value in items][::-1]
        colors = ["tab:green" if v >= 0 else "tab:red" for v in values]
        ax.barh(labels, values, color=colors)
        ax.axvline(0, color="black", linewidth=0.8)
        ax.set_xlabel("Change in monthly net profit for a +10% factor change")
    else:
        ax.text(0.5, 0.5, "No sensitivity data", ha="center", va="center", transform=ax.transAxes)
    ax.set_title(f"Sensitivity ranking: {project.name}")
    ax.grid(alpha=0.3, axis="x")
    fig.tight_layout()

    path = EVALUATION_DIR / f"{project.name}_sensitivity_chart.png"
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _money(value: float) -> str:
    return f"{float(value):,.2f}"


def _payback_text(value: float) -> str:
    if math.isinf(value):
        return "Never (no positive net profit)"
    return f"{value:.1f} months"


def _orders_text(value: float) -> str:
    if math.isinf(value):
        return "N/A (no positive contribution)"
    return f"{value:,.1f}"


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "|" + "|".join(["---"] * len(headers)) + "|"]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    lines.append("")
    return lines


def _build_markdown(project: Project, results: dict[str, Any],
                    break_even_img: str, sensitivity_img: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Store Feasibility Report: {project.name}")
    add("")
    add(f"_Generated on {datetime.now():%Y-%m-%d %H:%M}_")
    add("")

    add("## 1. Project Overview")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (longitude, latitude)", f"{project.longitude:.5f}, {project.latitude:.5f}"],
            ["Initial investment", _money(project.initial_investment)],
        ],
    )
    add("### Category composition")
    add("")
    total_ratio = sum(float(v) for v in project.categories.values())
    rows = []
    for name, ratio in project.categories.items():
        share = float(ratio) / total_ratio if total_ratio > 0 else 0.0
        rows.append([name, f"{share:.1%}"])
    lines += _table(["Category", "Share"], rows)

    add("## 2. Key Performance Indicators")
    add("")
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:,.1f}"],
            ["Customer unit price (after subsidy)", _money(results["avg_item_price"])],
            ["Monthly revenue", _money(results["monthly_revenue"])],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1%}"],
            ["Monthly net profit", _money(results["net_profit"])],
            ["Net profit margin", f"{results['net_profit_margin']:.1%}"],
            ["Payback period", _payback_text(results["payback_period_months"])],
            ["Break-even monthly orders", _orders_text(results["break_even_monthly_orders"])],
            ["Margin of safety", f"{results['margin_of_safety']:.1%}"],
        ],
    )

    add("## 3. Order Volume Forecast")
    add("")
    periods = results.get("period_daily_orders", {})
    lines += _table(
        ["Time period", "Daily orders"],
        [
            ["Weekday (Mon-Fri)", f"{periods.get('weekday', 0.0):,.1f}"],
            ["Weekend (Sat-Sun)", f"{periods.get('weekend', 0.0):,.1f}"],
            ["Holiday", f"{periods.get('holiday', 0.0):,.1f}"],
        ],
    )
    weekly = list(results.get("weekly_curve", []))
    if weekly:
        lines += _table(
            ["Day"] + list(WEEKDAY_LABELS),
            [["Orders"] + [f"{v:,.1f}" for v in weekly]],
        )

    add("## 4. Cost Structure")
    add("")
    cost_rows = [[name.replace("_", " ").capitalize(), _money(value)]
                 for name, value in results["cost_per_order"].items()]
    cost_rows.append(["**Variable cost per order**", _money(results["variable_cost_per_order"])])
    cost_rows.append(["**Contribution margin per order**", _money(results["contribution_margin_per_order"])])
    lines += _table(["Per-order item", "Amount"], cost_rows)
    lines += _table(
        ["Monthly fixed cost", "Amount"],
        [[name.capitalize(), _money(value)] for name, value in results["fixed_costs"].items()]
        + [["**Total fixed cost**", _money(results["monthly_fixed_cost"])]],
    )
    add("### Tiered cost adjustments")
    add("")
    if results.get("tier_adjustments"):
        for item in results["tier_adjustments"]:
            add(f"- {item}")
    else:
        add("- No tier thresholds reached at the forecast volume.")
    add("")

    add("## 5. Contribution Margin by Category")
    add("")
    lines += _table(
        ["Category", "Estimated unit contribution"],
        [[name, _money(value)] for name, value in results.get("category_unit_contribution", {}).items()],
    )

    add("## 6. Break-even Analysis")
    add("")
    add(f"- Break-even: {_orders_text(results['break_even_monthly_orders'])} orders per month "
        f"({_orders_text(results['break_even_daily_orders'])} per day)")
    add(f"- Forecast: {results['monthly_orders']:,.0f} orders per month")
    add("")
    add(f"![Break-even chart]({break_even_img})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    sensitivity = list(results.get("sensitivity_analysis", []))
    lines += _table(
        ["Rank", "Factor", "Change in monthly net profit (+10%)"],
        [[i, FACTOR_LABELS.get(str(name), str(name)), f"{float(delta):+,.2f}"]
         for i, (name, delta) in enumerate(sensitivity, 1)],
    )
    add(f"![Sensitivity chart]({sensitivity_img})")
    add("")

    add("## 8. Key Factors Affecting Profitability")
    add("")
    if sensitivity:
        for name, delta in sensitivity[:3]:
            direction = "improves" if float(delta) >= 0 else "reduces"
            add(f"- **{FACTOR_LABELS.get(str(name), str(name))}**: a 10% increase {direction} "
                f"monthly net profit by {abs(float(delta)):,.2f}.")
    else:
        add("- No sensitivity data available.")
    add("")

    add("## 9. Suggestions")
    add("")
    for index, text in enumerate(results.get("suggestions", []), 1):
        add(f"{index}. {text}")
    add("")

    return "\n".join(lines)
