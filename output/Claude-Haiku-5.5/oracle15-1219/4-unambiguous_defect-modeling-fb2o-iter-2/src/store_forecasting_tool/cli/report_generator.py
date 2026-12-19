"""Markdown feasibility report generation with break-even chart."""

from __future__ import annotations

import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import perform_sensitivity_analysis  # noqa: E402
from ..config import DAYS_PER_MONTH  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if math.isinf(value):
        return "N/A"
    return f"{value:,.2f}"


def _payback(value: float) -> str:
    if math.isinf(value):
        return "Never (not paid back under current assumptions)"
    return f"{value:.1f} months"


def _table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return lines


def _draw_break_even_chart(results: dict, path: Path) -> Path:
    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    fixed = float(results["monthly_fixed_costs"])
    var_per_order = float(results["variable_cost_per_order"])
    be_orders = float(results["break_even_orders_per_day"])
    be_finite = math.isfinite(be_orders)

    x_max = max(orders * 2.0, (be_orders * 2.0) if be_finite else 0.0, 10.0)
    xs = [x_max * i / 49.0 for i in range(50)]
    revenue = [price * x * DAYS_PER_MONTH for x in xs]
    cost = [fixed + var_per_order * x * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Revenue (base price)")
    ax.plot(xs, cost, color="tab:orange", label="Total cost (base unit costs)")
    for factor, style in ((0.9, ":"), (1.1, "-.")):
        scenario = [price * factor * x * DAYS_PER_MONTH for x in xs]
        ax.plot(xs, scenario, linestyle=style, color="tab:cyan",
                label=f"Revenue (price {int(round((factor - 1) * 100)):+d}%)")
    if be_finite:
        ax.axvline(be_orders, linestyle="--", color="gray", linewidth=1)
        ax.scatter([be_orders], [price * be_orders * DAYS_PER_MONTH], color="red", zorder=5,
                   label=f"Break-even ({be_orders:.1f} orders/day)")
    ax.scatter([orders], [price * orders * DAYS_PER_MONTH], color="green", zorder=5,
               label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title("Break-even analysis")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def generate_md_report(project: Any, analysis_results: dict) -> str:
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(results, chart_path)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    prediction = results.get("prediction", {}) or {}
    breakdown = results.get("cost_breakdown", {}) or {}
    be_orders = float(results.get("break_even_orders_per_day", math.inf))
    be_revenue = float(results.get("break_even_revenue", math.inf))

    lines: list[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    lines.append("")

    lines.append("## 1. Project Overview")
    lines.extend(_table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Location (longitude, latitude)", f"{project.longitude:.4f}, {project.latitude:.4f}"],
        ["Initial investment", _money(project.initial_investment)],
    ]))
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.extend(_table(["KPI", "Value"], [
        ["Average daily orders", f"{results['predicted_daily_orders']:.1f}"],
        ["Customer unit price", _money(results["avg_item_price"])],
        ["Gross profit margin", f"{results['gross_profit_margin']:.2%}"],
        ["Monthly net profit", _money(results["net_profit"])],
        ["Payback period", _payback(float(results["payback_period_months"]))],
        ["Monthly revenue", _money(results.get("monthly_revenue", 0.0))],
    ]))
    lines.append("")

    lines.append("## 3. Order Volume Forecast")
    stages = prediction.get("conversion_stages", [])
    if stages:
        lines.extend(_table(["Stage", "Order", "Conversion rate", "Basis"], [
            [s["stageName"], s["stageOrder"], f"{float(s['conversionRate']):.4f}", s["basis"]]
            for s in stages
        ]))
        lines.append("")
    period_avg = prediction.get("period_average_orders", {})
    if period_avg:
        lines.extend(_table(["Period type", "Average daily orders"], [
            [k, f"{v:.1f}"] for k, v in period_avg.items()
        ]))
        lines.append("")
    if prediction:
        lines.append(f"Subsidy rate: {prediction.get('subsidy_rate', 0.0):.1%}, "
                     f"price elasticity: {prediction.get('price_elasticity_coefficient', 0.0):.2f}.")
        lines.append("")

    lines.append("## 4. Cost Structure (monthly)")
    lines.extend(_table(["Cost item", "Amount"], [
        [k.replace("_", " ").capitalize(), _money(float(v))] for k, v in breakdown.items()
    ]))
    lines.append("")
    lines.append(f"- Variable cost per order: {_money(results['variable_cost_per_order'])}")
    lines.append(f"- Contribution per order: {_money(results['contribution_per_order'])}")
    lines.append(f"- Contribution margin ratio: {results['contribution_margin_ratio']:.2%}")
    lines.append(f"- Ingredient bulk discount applied: {results['ingredient_discount_rate']:.0%}")
    lines.append(f"- Delivery subsidy income: {_money(results['monthly_subsidy_income'])}")
    lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append(f"- Break-even orders per day: "
                 f"{'N/A' if math.isinf(be_orders) else f'{be_orders:.1f}'}")
    lines.append(f"- Break-even monthly revenue: {_money(be_revenue)}")
    lines.append("")
    lines.append(f"![Break-even chart](./{chart_path.name})")
    lines.append("")

    lines.append("## 6. Sensitivity Ranking")
    ranking = results.get("sensitivity_analysis", [])
    lines.extend(_table(["Rank", "Factor", "Net profit change per 10% move"], [
        [i + 1, name, _money(float(score))] for i, (name, score) in enumerate(ranking)
    ]))
    lines.append("")

    lines.append("## 7. Key Factors Affecting Profitability")
    for name, score in ranking[:3]:
        lines.append(f"- {name}: sensitivity score {_money(float(score))}")
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    for i, text in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{i}. {text}")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
