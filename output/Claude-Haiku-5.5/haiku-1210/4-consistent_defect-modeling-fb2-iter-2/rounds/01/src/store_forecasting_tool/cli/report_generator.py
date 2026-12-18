"""Feasibility report generation: Markdown report (text and tables only) and break-even chart."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    SENSITIVITY_PARAMETERS,
    customer_unit_price,
    perform_sensitivity_analysis,
    profit_at_volume,
)
from ..core.project_models import check_benchmarks  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

FACTOR_LABELS = {
    "avg_item_price": "Average item price",
    "daily_customers": "Daily customer traffic",
    "conversion_rate": "Order conversion rate",
    "ingredient_cost_ratio": "Ingredient cost ratio",
    "packaging_cost_ratio": "Packaging cost ratio",
    "monthly_rent": "Monthly rent",
    "monthly_labor_cost": "Monthly labor cost",
    "monthly_marketing_cost": "Monthly marketing cost",
    "commission_rate": "Commission rate",
    "platform_fee_rate": "Platform fee rate",
    "platform_subsidy_rate": "Platform subsidy rate",
    "price_elasticity": "Price elasticity coefficient",
    "category_influence_factor": "Category influence factor",
}


def _money(value: float) -> str:
    return "never" if not math.isfinite(value) else f"{value:,.2f}"


def _months(value: float) -> str:
    return "Never pays back" if not math.isfinite(value) else f"{value:.1f}"


def _orders(value: float) -> str:
    return "not reachable" if not math.isfinite(value) else f"{value:,.1f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _save_break_even_chart(project, results: dict) -> Path:
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    unit_price = float(results.get("customer_unit_price", customer_unit_price(project)))

    upper = max(predicted * 2.0, 10.0)
    if math.isfinite(break_even):
        upper = max(upper, break_even * 1.5)
    steps = 40
    xs = [upper * i / steps for i in range(steps + 1)]
    ys = [profit_at_volume(project, x, unit_price) for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="#1f77b4", label="Monthly net profit")
    ax.axhline(0, color="grey", linewidth=1)
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle="--",
                   label=f"Break-even: {break_even:.1f} orders/day")
    if predicted > 0:
        ax.axvline(predicted, color="green", linestyle=":",
                   label=f"Forecast: {predicted:.1f} orders/day")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.grid(True, alpha=0.3)
    ax.legend()
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report as Markdown and return the written file path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    _save_break_even_chart(project, results)

    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", float("inf")))
    payback = float(results.get("payback_period_months", float("inf")))
    net_profit = float(results.get("net_profit", 0.0))
    revenue = float(results.get("monthly_revenue", 0.0))
    fixed_costs = results.get("fixed_cost_breakdown", {})

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    lines += _table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
    ])
    lines.append("")
    if project.categories:
        lines.append("Category composition:")
        lines.append("")
        lines += _table(["Category", "Proportion"],
                        [[k, _pct(v)] for k, v in project.categories.items()])
        lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(["KPI", "Value", "Unit"], [
        ["Average daily order volume", f"{predicted:,.1f}", "orders/day"],
        ["Customer unit price", f"{results.get('customer_unit_price', 0.0):,.2f}", "currency/order"],
        ["Gross profit margin", _pct(float(results.get("gross_profit_margin", 0.0))), "%"],
        ["Net profit", _money(net_profit), "currency/month"],
        ["Payback period", _months(payback), "months"],
    ])
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    stages = results.get("conversion_stages", [])
    if stages:
        lines += _table(["Stage", "Conversion rate", "Basis"], [
            [s["stage_name"], f"{s['conversion_rate']:.4f}", s["basis"]] for s in stages])
        lines.append("")
    lines.append(f"Exposure (daily): {float(results.get('exposure') or 0.0):,.1f}")
    lines.append("")
    curves = results.get("volume_fluctuation", {})
    if curves:
        lines += _table(
            ["Period", "Level index", "Forecast orders/day", "Trend", "Seasonal", "Residual"],
            [[name, f"{c['level_index']:.3f}", f"{c['predicted_daily_orders']:,.1f}",
              f"{c['trend_component']:.3f}", f"{c['seasonal_component']:.3f}",
              f"{c['residual_component']:.3f}"] for name, c in curves.items()])
        lines.append("")

    lines.append("## 4. Cost Structure and Contribution Margin")
    lines.append("")
    lines += _table(["Cost item", "Type", "Monthly amount"],
                    [[k.capitalize(), "Fixed", _money(v)] for k, v in fixed_costs.items()]
                    + [["Ingredients and packaging", "Variable", "per order"],
                       ["Commission and platform fees", "Variable", "per order"]])
    lines.append("")
    lines += _table(["Metric", "Value"], [
        ["Monthly fixed costs", _money(float(results.get("monthly_fixed_costs", 0.0)))],
        ["Variable cost per order", _money(float(results.get("variable_cost_per_order", 0.0)))],
        ["Unit contribution", _money(float(results.get("unit_contribution", 0.0)))],
        ["Contribution margin ratio", _pct(float(results.get("contribution_margin_ratio", 0.0)))],
        ["Ingredient bulk discount applied", _pct(float(results.get("tier_discounts", {}).get("ingredient", 0.0)))],
        ["Platform fee discount applied", _pct(float(results.get("tier_discounts", {}).get("platform_fee", 0.0)))],
    ])
    lines.append("")
    lines.append("Tiered cost rules:")
    lines.append("")
    for rule in results.get("tiered_cost_rules", []):
        lines.append(f"- {rule}")
    lines.append("")
    categories = results.get("category_contributions", {})
    if categories:
        lines.append("Category contribution:")
        lines.append("")
        lines += _table(["Category", "Share", "Unit contribution"],
                        [[k, _pct(v["share"]), _money(v["unit_contribution"])]
                         for k, v in categories.items()])
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines.append(f"Break-even average daily orders: {_orders(break_even)}")
    lines.append("")
    lines.append(f"Forecast average daily orders: {predicted:,.1f}")
    lines.append("")
    scenarios = results.get("break_even_scenarios", [])
    if scenarios:
        lines += _table(["Daily orders", "Monthly net profit", "Status"],
                        [[f"{orders:,.1f}", _money(profit),
                          "Profit" if profit >= 0 else "Loss"] for orders, profit in scenarios])
        lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the absolute change in monthly net profit caused by a 10% increase "
                 "in each parameter. Rank 1 has the greatest impact.")
    lines.append("")
    sensitivity = list(results.get("sensitivity_analysis", []))
    ranked = sorted(sensitivity, key=lambda item: item[1], reverse=True)
    entry_order = {name: SENSITIVITY_PARAMETERS.index(name) + 1
                   if name in SENSITIVITY_PARAMETERS else 0
                   for name, _ in ranked}
    lines += _table(["Rank", "Parameter", "Parameter name", "Impact on monthly net profit", "Entry order"],
                    [[i + 1, FACTOR_LABELS.get(name, name), name, _money(impact), entry_order[name]]
                     for i, (name, impact) in enumerate(ranked)])
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability (in parameter entry order)")
    lines.append("")
    top_count = min(len(ranked), 5)
    top_names = [name for name, _ in ranked[:top_count]]
    for name in sorted(top_names, key=lambda n: entry_order[n]):
        impact = dict(ranked)[name]
        lines.append(f"- {entry_order[name]}. {FACTOR_LABELS.get(name, name)} (`{name}`): "
                     f"impact {_money(impact)}")
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    for i, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {suggestion}")
    lines.append("")

    lines.append("## 9. Benchmark Check")
    lines.append("")
    for line in check_benchmarks(project, revenue):
        lines.append(f"- {line}")
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
