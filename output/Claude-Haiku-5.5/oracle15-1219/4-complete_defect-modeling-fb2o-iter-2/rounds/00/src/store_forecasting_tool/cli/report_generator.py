"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..core.benchmarks import compare_with_benchmark  # noqa: E402
from ..core.paths import EVALUATION_DIR  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import is_safe_project_name  # noqa: E402
from ..analysis.prediction_engine import normalize_categories  # noqa: E402

DAYS_PER_MONTH = 30
__all__ = ["EVALUATION_DIR", "generate_md_report"]


def _num(value: Any, digits: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if not math.isfinite(number):
        return "n/a"
    return f"{number:,.{digits}f}"


def _ratio(part: float, whole: float) -> float:
    return part / whole if whole > 0 else 0.0


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _render_break_even_chart(project: Project, results: dict, path: Path) -> None:
    price = float(results.get("avg_item_price", project.avg_item_price))
    variable_per_order = float(results.get("variable_cost_per_order", 0.0))
    monthly_fixed = float(results.get("monthly_fixed_costs", 0.0))
    predicted = float(results.get("predicted_daily_orders", 0.0))
    break_even = float(results.get("break_even_daily_orders", math.inf))

    upper = max(predicted * 2.0, break_even * 1.5 if math.isfinite(break_even) else 0.0, 10.0)
    orders = [upper * i / 50.0 for i in range(51)]
    revenue = [x * price * DAYS_PER_MONTH for x in orders]
    cost = [monthly_fixed + variable_per_order * x * DAYS_PER_MONTH for x in orders]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(orders, revenue, label="Revenue", color="tab:blue")
    ax.plot(orders, cost, label="Total cost", color="tab:orange")
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter([break_even], [break_even * price * DAYS_PER_MONTH],
                   color="red", zorder=5, label=f"Break-even ({break_even:.1f} orders/day)")
    ax.axvline(predicted, linestyle=":", color="green", label=f"Forecast ({predicted:.1f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _build_markdown(project: Project, results: dict, chart_name: str) -> str:
    lines: list[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now():%Y-%m-%d %H:%M:%S}")
    add("")

    # 1. Overview
    add("## 1. Project Overview")
    add("")
    mix = ", ".join(f"{name} {share * 100:.1f}%" for name, share in normalize_categories(project.categories).items())
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Category mix", mix or "n/a"],
        ],
    )
    add("")

    # 2. KPIs
    payback = float(results.get("payback_period_months", math.inf))
    payback_text = _num(payback, 1) if math.isfinite(payback) else "Never pays back"
    add("## 2. Key Performance Indicators")
    add("")
    lines += _table(
        ["KPI", "Value", "Unit"],
        [
            ["Average daily orders", _num(results.get("predicted_daily_orders"), 1), "orders/day"],
            ["Customer unit price", _num(results.get("avg_item_price")), "CNY"],
            ["Gross profit margin", _num(results.get("gross_profit_margin"), 1), "%"],
            ["Net profit", _num(results.get("net_profit"), 0), "CNY/month"],
            ["Payback period", payback_text, "months"],
            ["Monthly revenue", _num(results.get("monthly_revenue"), 0), "CNY/month"],
        ],
    )
    add("")

    # 3. Cost structure
    add("## 3. Cost Structure")
    add("")
    cost_rows = [
        [item["name"], item["cost_behavior"], _num(item["amount"], 0)]
        for item in results.get("cost_items", [])
    ]
    lines += _table(["Cost item", "Behaviour", "Monthly amount (CNY)"], cost_rows or [["n/a", "n/a", "n/a"]])
    add("")

    # 4. Benchmarks
    revenue = float(results.get("monthly_revenue", 0.0))
    labor_ratio = _ratio(project.monthly_labor_cost, revenue)
    rent_ratio = _ratio(project.monthly_rent, revenue)
    gross_margin = float(results.get("gross_profit_margin", 0.0))
    add("## 4. Industry Benchmark Comparison")
    add("")
    lines += _table(
        ["Metric", "Project value", "Status"],
        [
            ["Ingredient cost ratio", f"{project.ingredient_cost_ratio:.1%}",
             compare_with_benchmark("ingredient_cost_ratio", project.ingredient_cost_ratio)],
            ["Packaging cost ratio", f"{project.packaging_cost_ratio:.1%}",
             compare_with_benchmark("packaging_cost_ratio", project.packaging_cost_ratio)],
            ["Labor cost ratio", f"{labor_ratio:.1%}",
             compare_with_benchmark("labor_cost_ratio", labor_ratio)],
            ["Rent cost ratio", f"{rent_ratio:.1%}",
             compare_with_benchmark("rent_cost_ratio", rent_ratio)],
            ["Gross profit margin", f"{gross_margin:.1f}%",
             compare_with_benchmark("gross_profit_margin", gross_margin)],
            ["Order conversion rate", f"{project.conversion_rate:.1%}",
             compare_with_benchmark("conversion_rate", project.conversion_rate)],
            ["Payback period (months)", payback_text,
             compare_with_benchmark("payback_period_months", payback)],
        ],
    )
    add("")

    # 5. Break-even
    be_daily = float(results.get("break_even_daily_orders", math.inf))
    be_revenue = float(results.get("break_even_monthly_revenue", math.inf))
    add("## 5. Break-even Analysis")
    add("")
    add(f"- Break-even orders: {_num(be_daily, 1)} orders/day" if math.isfinite(be_daily)
        else "- Break-even orders: not reachable (contribution per order is not positive)")
    add(f"- Break-even revenue: {_num(be_revenue, 0)} CNY/month" if math.isfinite(be_revenue)
        else "- Break-even revenue: n/a")
    add("")
    scenario_rows = [
        [s["scenario_name"], _num(s["order_volume"], 1), _num(s["total_revenue"], 0),
         _num(s["total_cost"], 0), _num(s["profit"], 0)]
        for s in results.get("break_even_scenarios", [])
    ]
    lines += _table(
        ["Scenario", "Orders/day", "Revenue (CNY/month)", "Total cost (CNY/month)", "Profit (CNY/month)"],
        scenario_rows or [["n/a", "n/a", "n/a", "n/a", "n/a"]],
    )
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    # 6. Sensitivity
    add("## 6. Sensitivity Ranking")
    add("")
    ranking = results.get("sensitivity_analysis")
    if ranking:
        rows = [[str(index), name, f"{float(score):+.2f}"] for index, (name, score) in enumerate(ranking, 1)]
        lines += _table(["Rank", "Factor", "Net margin change per +10% (points)"], rows)
    else:
        add("Sensitivity analysis has not been run.")
    add("")

    # 7. Recommendations
    add("## 7. Recommendations")
    add("")
    suggestions = results.get("suggestions")
    if suggestions:
        for index, text in enumerate(suggestions, 1):
            add(f"{index}. {text}")
    else:
        add("Sensitivity analysis has not been run; no recommendations available.")
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the feasibility report (Markdown) and break-even chart (PNG).

    Returns:
        Path of the written .md file as a string.
    """
    if not is_safe_project_name(project.name):
        raise ValueError(f"Invalid project name for report: '{project.name}'")

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"

    _render_break_even_chart(project, analysis_results, chart_path)
    content = _build_markdown(project, analysis_results, chart_path.name)
    report_path.write_text(content, encoding="utf-8")
    return str(report_path)
