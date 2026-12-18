"""Markdown feasibility report generation with break-even chart export."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYS_BACK_MONTHS,
    break_even_daily_orders,
    build_cost_items,
    monthly_net_profit_at,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import get_benchmark  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validation import validate_project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
SCENARIO_FACTORS = (0.5, 0.75, 1.0, 1.25, 1.5)
TOP_FACTOR_COUNT = 5


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYS_BACK_MONTHS:
        return "Not reached within planning horizon"
    return f"{months:.1f} months"


def _table(headers: List[str], rows: List[List[object]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |")
    lines.append("")
    return lines


def _draw_break_even_chart(project: Project, results: dict, chart_path: Path) -> Path:
    daily = float(results["predicted_daily_orders"])
    break_even = break_even_daily_orders(project, daily)
    reference = break_even if math.isfinite(break_even) else daily
    upper = max(daily * 2.0, reference * 1.5, 10.0)
    xs = [upper * i / 100.0 for i in range(101)]
    ys = [monthly_net_profit_at(project, x) for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, ys, color="steelblue", label="Monthly net profit")
    ax.axhline(0, color="grey", linestyle="--", linewidth=1)
    if math.isfinite(break_even):
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")
    ax.scatter([daily], [results["net_profit"]], color="green", zorder=5,
               label="Predicted operating point")
    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
    return chart_path


def _build_markdown(project: Project, results: dict, prediction: dict, validation, chart_name: str) -> List[str]:
    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    net_profit = float(results["net_profit"])
    gross_margin = float(results["gross_profit_margin"])
    payback = float(results["payback_period_months"])
    revenue = daily * DAYS_PER_MONTH * price
    break_even = break_even_daily_orders(project, daily)
    sensitivity = list(results["sensitivity_analysis"])
    suggestions = list(results["suggestions"])
    curves = prediction["order_volume_curves"]

    lines: List[str] = []
    add = lines.append
    add(f"# Feasibility Report: {project.name}")
    add("")
    add(f"*Generated at {datetime.now():%Y-%m-%d %H:%M:%S}*")
    add("")

    add("## 1. Store Profile")
    add("")
    categories = ", ".join(f"{k} {_pct(v)}" for k, v in project.categories.items())
    lines.extend(_table(["Item", "Value"], [
        ["City", project.city],
        ["Region", project.area],
        ["Business district type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Category composition", categories or "N/A"],
    ]))

    add("## 2. Key Performance Indicators")
    add("")
    lines.extend(_table(["KPI", "Value"], [
        ["Average daily order volume", f"{daily:,.1f} orders"],
        ["Customer unit price (after subsidy)", _money(price)],
        ["Gross profit margin", _pct(gross_margin)],
        ["Monthly net profit", _money(net_profit)],
        ["Payback period", _payback_text(payback)],
    ]))

    add("## 3. Order Volume Forecast")
    add("")
    lines.extend(_table(["Stage / Metric", "Value"], [
        ["Exposure (location-adjusted)", f"{prediction['exposure']:,.1f}"],
        ["Location factor", f"{prediction['location_factor']:.2f}"],
        ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
        ["Category match score", f"{prediction['category_match']:.3f}"],
        ["Category influence factor", f"{prediction['category_influence']:.3f}"],
        ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
        ["Platform subsidy rate", _pct(prediction["platform_subsidy_rate"])],
        ["Price demand multiplier", f"{prediction['price_demand_multiplier']:.3f}"],
        ["Weekday daily orders (curve)", f"{curves['weekday']:.2f}"],
        ["Weekend daily orders (curve)", f"{curves['weekend']:.2f}"],
        ["Holiday daily orders (curve)", f"{curves['holiday']:.2f}"],
    ]))
    add(f"Decomposition method: {curves['decomposition_method']}.")
    add("")

    add("## 4. Cost Structure (Monthly)")
    add("")
    cost_items = build_cost_items(project, daily)
    rows = [[item["name"], _money(float(item["amount"])), item["cost_behavior"], item["cost_category"]]
            for item in cost_items]
    lines.extend(_table(["Cost item", "Amount", "Behavior", "Category"], rows))
    fixed_total = sum(float(i["amount"]) for i in cost_items if i["cost_behavior"] == "fixed")
    variable_total = sum(float(i["amount"]) for i in cost_items if i["cost_behavior"] == "variable")
    add(f"Total fixed costs: {_money(fixed_total)}. Total variable costs: {_money(variable_total)}. "
        f"Monthly revenue: {_money(revenue)}.")
    add("")

    add("## 5. Break-even Analysis")
    add("")
    if math.isfinite(break_even):
        margin_of_safety = (daily - break_even) / daily if daily > 0 else 0.0
        add(f"- Break-even average daily orders: **{break_even:.1f}**")
        add(f"- Predicted average daily orders: **{daily:.1f}**")
        add(f"- Margin of safety: **{_pct(margin_of_safety)}**")
    else:
        add("- Break-even is not reachable: the contribution per order is not positive.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")
    scenario_rows = []
    for factor in SCENARIO_FACTORS:
        orders = daily * factor
        scenario_rows.append([_pct(factor), f"{orders:,.1f}", _money(monthly_net_profit_at(project, orders))])
    lines.extend(_table(["Volume scenario", "Daily orders", "Monthly net profit"], scenario_rows))

    add("## 6. Sensitivity Ranking")
    add("")
    rank_rows = [[i, name, _money(impact)] for i, (name, impact) in enumerate(sensitivity, start=1)]
    lines.extend(_table(["Rank", "Factor", "Net profit impact per 10% change"], rank_rows))

    add("## 7. Key Factors Affecting Profitability")
    add("")
    for rank, (name, impact) in enumerate(sensitivity[:TOP_FACTOR_COUNT], start=1):
        direction = "raises" if impact >= 0 else "lowers"
        add(f"{rank}. **{name}** - a 10% increase {direction} monthly net profit by {_money(abs(impact))}.")
    add("")

    add("## 8. Benchmark Comparison")
    add("")
    labor_ratio = project.monthly_labor_cost / revenue if revenue > 0 else 0.0
    rent_ratio = project.monthly_rent / revenue if revenue > 0 else 0.0
    marketing_ratio = project.monthly_marketing_cost / revenue if revenue > 0 else 0.0
    checks = [
        ("Gross profit margin", gross_margin, "gross_profit_margin", True),
        ("Ingredient cost ratio", project.ingredient_cost_ratio, "ingredient_cost_ratio", False),
        ("Packaging cost ratio", project.packaging_cost_ratio, "packaging_cost_ratio", False),
        ("Labor cost ratio", labor_ratio, "labor_cost_ratio", False),
        ("Rent cost ratio", rent_ratio, "rent_cost_ratio", False),
        ("Marketing cost ratio", marketing_ratio, "marketing_cost_ratio", False),
        ("In-store conversion rate", project.conversion_rate, "conversion_rate", True),
    ]
    bench_rows = []
    for label, actual, metric, higher_is_better in checks:
        bench = get_benchmark(metric)
        meets = actual >= bench if higher_is_better else actual <= bench
        bench_rows.append([label, _pct(actual), _pct(bench), "Meets" if meets else "Outside"])
    lines.extend(_table(["Metric", "Project", "Benchmark", "Status"], bench_rows))

    add("## 9. Improvement Suggestions")
    add("")
    for index, text in enumerate(suggestions, start=1):
        add(f"{index}. {text}")
    add("")

    add("## 10. Data Validation Notes")
    add("")
    if not validation.errors and not validation.warnings:
        add("No validation issues were found.")
    for error in validation.errors:
        add(f"- [ERROR] {error}")
    for warning in validation.warnings:
        add(f"- [WARNING] {warning}")
    add("")
    return lines


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write a Markdown feasibility report and break-even chart; return the report path."""
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    validation = validate_project(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    lines = _build_markdown(project, results, prediction, validation, chart_path.name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return str(report_path)
