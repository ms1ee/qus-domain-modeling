"""Feasibility report generation: Markdown report (text and tables only) and break-even chart."""

from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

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


def _num(value: float) -> str:
    """Plain two-decimal number; infinite values are written as 'inf'."""
    value = float(value)
    if not math.isfinite(value):
        return "inf"
    return f"{value:.2f}"


def _pct(value: float) -> str:
    """Percentage with two decimals and a % sign; infinite values are 'inf'."""
    value = float(value)
    if not math.isfinite(value):
        return "inf"
    return f"{value * 100:.2f}%"


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _save_break_even_chart(project, results: dict) -> Optional[Path]:
    """Write the break-even chart. Returns the path, or None if the chart could not be written."""
    try:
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
        try:
            ax.plot(xs, ys, color="#1f77b4", label="Monthly net profit")
            ax.axhline(0, color="grey", linewidth=1)
            if math.isfinite(break_even):
                ax.axvline(break_even, color="red", linestyle="--",
                           label=f"Break-even: {break_even:.2f} orders/day")
            if predicted > 0:
                ax.axvline(predicted, color="green", linestyle=":",
                           label=f"Forecast: {predicted:.2f} orders/day")
            ax.set_title(f"Break-even analysis: {project.name}")
            ax.set_xlabel("Average daily orders")
            ax.set_ylabel("Monthly net profit")
            ax.grid(True, alpha=0.3)
            ax.legend()
            path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
            fig.savefig(path, dpi=120, bbox_inches="tight")
        finally:
            plt.close(fig)
        return path
    except Exception as exc:  # the chart must never block the Markdown export
        print(f"Warning: break-even chart could not be written ({exc}).", file=sys.stderr)
        return None


def generate_md_report(project, analysis_results) -> str:
    """Write the feasibility report as Markdown (text and tables only) and return its path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    chart_path = _save_break_even_chart(project, results)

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
        lines.append("## Category Composition")
        lines.append("")
        lines += _table(["Category", "Proportion"],
                        [[k, _pct(v)] for k, v in project.categories.items()])
        lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines += _table(["KPI", "Value", "Unit"], [
        ["Average daily order volume", _num(predicted), "orders/day"],
        ["Customer unit price", _num(results.get("customer_unit_price", 0.0)), "currency/order"],
        ["Gross profit margin", _pct(float(results.get("gross_profit_margin", 0.0))), "%"],
        ["Net profit", _num(net_profit), "currency/month"],
        ["Payback period", _num(payback), "months"],
    ])
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    lines.append("")
    stages = results.get("conversion_stages", [])
    if stages:
        lines += _table(["Stage", "Conversion rate", "Basis"], [
            [s["stage_name"], f"{s['conversion_rate']:.4f}", s["basis"]] for s in stages])
        lines.append("")
    lines.append(f"Exposure (daily): {_num(float(results.get('exposure') or 0.0))}")
    lines.append("")
    curves = results.get("volume_fluctuation", {})
    if curves:
        lines += _table(
            ["Period", "Level index", "Forecast orders/day", "Trend", "Seasonal", "Residual"],
            [[name, f"{c['level_index']:.3f}", _num(c["predicted_daily_orders"]),
              f"{c['trend_component']:.3f}", f"{c['seasonal_component']:.3f}",
              f"{c['residual_component']:.3f}"] for name, c in curves.items()])
        lines.append("")

    lines.append("## 4. Cost Structure and Contribution Margin")
    lines.append("")
    lines += _table(["Cost item", "Type", "Monthly amount"],
                    [[k.capitalize(), "Fixed", _num(v)] for k, v in fixed_costs.items()]
                    + [["Ingredients and packaging", "Variable", "per order"],
                       ["Commission and platform fees", "Variable", "per order"]])
    lines.append("")
    tier = results.get("tier_discounts", {})
    lines += _table(["Metric", "Value"], [
        ["Monthly fixed costs", _num(float(results.get("monthly_fixed_costs", 0.0)))],
        ["Variable cost per order", _num(float(results.get("variable_cost_per_order", 0.0)))],
        ["Unit contribution", _num(float(results.get("unit_contribution", 0.0)))],
        ["Contribution margin ratio", _pct(float(results.get("contribution_margin_ratio", 0.0)))],
        ["Ingredient bulk discount applied", _pct(float(tier.get("ingredient", 0.0)))],
        ["Platform fee discount applied", _pct(float(tier.get("platform_fee", 0.0)))],
    ])
    lines.append("")
    rules = results.get("tiered_cost_rules", [])
    if rules:
        lines += _table(["Tiered cost rule"], [[r] for r in rules])
        lines.append("")
    categories = results.get("category_contributions", {})
    if categories:
        lines += _table(["Category", "Share", "Unit contribution"],
                        [[k, _pct(v["share"]), _num(v["unit_contribution"])]
                         for k, v in categories.items()])
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    lines += _table(["Metric", "Value", "Unit"], [
        ["Break-even average daily orders", _num(break_even), "orders/day"],
        ["Forecast average daily orders", _num(predicted), "orders/day"],
    ])
    lines.append("")
    scenarios = results.get("break_even_scenarios", [])
    if scenarios:
        lines += _table(["Daily orders", "Monthly net profit", "Status"],
                        [[_num(orders), _num(profit),
                          "Profit" if profit >= 0 else "Loss"] for orders, profit in scenarios])
        lines.append("")
    if chart_path is not None:
        lines.append(f"Break-even chart file: {chart_path}")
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
                    [[i + 1, FACTOR_LABELS.get(name, name), name, _num(impact), entry_order[name]]
                     for i, (name, impact) in enumerate(ranked)])
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability (in parameter entry order)")
    lines.append("")
    top = ranked[:min(len(ranked), 5)]
    impact_by_name = dict(ranked)
    top_names = sorted((name for name, _ in top), key=lambda n: entry_order[n])
    lines += _table(["Entry order", "Parameter", "Parameter name", "Impact on monthly net profit"],
                    [[entry_order[n], FACTOR_LABELS.get(n, n), n, _num(impact_by_name[n])]
                     for n in top_names])
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    suggestions = results.get("suggestions", [])
    lines += _table(["No.", "Suggestion"],
                    [[i, s] for i, s in enumerate(suggestions, start=1)])
    lines.append("")

    lines.append("## 9. Benchmark Check")
    lines.append("")
    lines += _table(["Benchmark result"], [[line] for line in check_benchmarks(project, revenue)])
    lines.append("")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
