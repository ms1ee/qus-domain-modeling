"""Markdown feasibility report and break-even chart generation."""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    break_even_daily_orders,
    category_contributions,
    fixed_cost_breakdown,
    monthly_fixed_cost,
    monthly_revenue,
    monthly_variable_cost,
    perform_sensitivity_analysis,
    variable_cost_breakdown,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import Project  # noqa: E402
from ..core.validators import validate_project  # noqa: E402

# <task root>/evaluation/ (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _money(value: float) -> str:
    if not math.isfinite(value):
        return "n/a"
    return f"{value:,.2f}"


def _percent(value: float) -> str:
    if not math.isfinite(value):
        return "n/a"
    return f"{value * 100:.2f}%"


def _months(value: float) -> str:
    if not math.isfinite(value):
        return "never (no positive net profit)"
    return f"{value:.1f} months"


def _orders(value: float) -> str:
    if not math.isfinite(value):
        return "not reachable"
    return f"{value:.1f} orders/day"


def draw_break_even_chart(project: Project, analysis_results: dict, output_path: Path) -> Path:
    """Draw monthly revenue vs. total cost across order volumes and save as PNG."""
    predicted = float(analysis_results.get("predicted_daily_orders", 0.0))
    break_even = break_even_daily_orders(project, predicted)
    finite_break_even = math.isfinite(break_even)

    upper = max(predicted * 2.0, break_even * 1.5 if finite_break_even else 0.0, 20.0)
    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [monthly_revenue(project, x) for x in xs]
    costs = [monthly_variable_cost(project, x) + monthly_fixed_cost(project) for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, color="tab:blue", label="Monthly revenue")
    ax.plot(xs, costs, color="tab:red", label="Total monthly cost")

    for factor, label in ((0.8, "-20% orders"), (1.0, "Base forecast"), (1.2, "+20% orders")):
        x = predicted * factor
        ax.scatter([x], [monthly_revenue(project, x)], zorder=3,
                   label=f"{label} ({x:.1f}/day)")

    if finite_break_even:
        ax.axvline(break_even, linestyle="--", color="gray",
                   label=f"Break-even: {break_even:.1f} orders/day")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly amount (CNY)")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=120)
    plt.close(fig)
    return output_path


def _table(lines: List[str], headers: List[str], rows: List[List[str]]) -> None:
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join("---" for _ in headers) + " |")
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")


def _build_markdown(project: Project, results: dict, prediction: dict,
                    validation, chart_name: str) -> str:
    lines: List[str] = []
    add = lines.append
    daily = float(results["predicted_daily_orders"])
    variable = variable_cost_breakdown(project, daily)
    fixed = fixed_cost_breakdown(project)

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    _table(lines, ["Item", "Value"], [
        ["City", project.city or "-"],
        ["Region / area", project.area or "-"],
        ["Business district type", project.business_circle_type or "-"],
        ["Longitude / latitude", f"{project.longitude:.6f} / {project.latitude:.6f}"],
        ["Average list price (CNY)", _money(project.avg_item_price)],
        ["Daily potential customers", f"{project.daily_customers:,.0f}"],
    ])
    add("Category composition:")
    add("")
    _table(lines, ["Category", "Share"],
           [[name, _percent(ratio)] for name, ratio in project.categories.items()])

    add("## 2. Key Performance Indicators")
    add("")
    _table(lines, ["KPI", "Value"], [
        ["Average daily orders", f"{daily:.1f}"],
        ["Customer unit price (after subsidy, CNY)", _money(float(results.get("avg_item_price", 0.0)))],
        ["Gross profit margin", _percent(float(results["gross_profit_margin"]))],
        ["Contribution margin ratio", _percent(float(results.get("contribution_margin_ratio", 0.0)))],
        ["Monthly revenue (CNY)", _money(float(results.get("monthly_revenue", 0.0)))],
        ["Monthly net profit (CNY)", _money(float(results["net_profit"]))],
        ["Annual net profit (CNY)", _money(float(results.get("annual_net_profit", 0.0)))],
        ["Payback period", _months(float(results["payback_period_months"]))],
        ["Break-even daily orders", _orders(float(results.get("break_even_daily_orders", math.inf)))],
        ["Safety margin", _percent(float(results.get("safety_margin", 0.0)))],
    ])

    add("## 3. Order Volume Forecast")
    add("")
    _table(lines, ["Forecast tier", "Value"], [
        ["Location exposure factor", f"{prediction['location_factor']:.3f}"],
        ["Exposure rate", _percent(prediction["exposure_rate"])],
        ["Exposed customers / day", f"{prediction['exposed_customers']:.1f}"],
        ["Category match index", f"{prediction['category_match_index']:.3f}"],
        ["In-store conversion rate", _percent(prediction["in_store_conversion_rate"])],
        ["Order conversion rate", _percent(prediction["order_conversion_rate"])],
        ["Platform subsidy rate", _percent(prediction["subsidy_rate"])],
        ["Price elasticity", f"{prediction['price_elasticity']:.2f}"],
        ["Subsidy demand uplift", f"{prediction['subsidy_order_uplift']:.3f}x"],
        ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
        ["Weekday orders / day", f"{prediction['weekday_orders']:.1f}"],
        ["Weekend orders / day", f"{prediction['weekend_orders']:.1f}"],
        ["Holiday orders / day", f"{prediction['holiday_orders']:.1f}"],
    ])
    add("Daily fluctuation curve (STL-based):")
    add("")
    _table(lines, ["Day", "Orders"],
           [[day, f"{value:.1f}"] for day, value in prediction["daily_fluctuation_curve"].items()])

    add("## 4. Cost Structure")
    add("")
    add("Fixed costs (monthly, CNY):")
    add("")
    _table(lines, ["Item", "Amount"], [
        ["Rent", _money(fixed["rent"])],
        ["Core personnel salaries", _money(fixed["core_labor"])],
        ["Promotion / marketing", _money(fixed["promotion"])],
        ["Equipment depreciation", _money(fixed["equipment_depreciation"])],
        ["Total fixed costs", _money(fixed["total"])],
    ])
    add("Variable costs (share of revenue, after tiered discounts):")
    add("")
    _table(lines, ["Item", "Ratio"], [
        ["Ingredients", _percent(variable["ingredient"])],
        ["Packaging", _percent(variable["packaging"])],
        ["Delivery commission", _percent(variable["commission"])],
        ["Platform fee", _percent(variable["platform_fee"])],
        ["Total variable cost ratio", _percent(variable["total"])],
        ["Bulk ingredient discount applied", _percent(variable["ingredient_discount"])],
        ["Platform fee relief applied", _percent(variable["platform_fee_relief"])],
    ])
    add("Contribution by category:")
    add("")
    categories = category_contributions(project, daily)
    _table(lines, ["Category", "Share", "Est. price (CNY)", "Unit contribution (CNY)", "Monthly contribution (CNY)"],
           [[name, _percent(item["share"]), _money(item["estimated_price"]),
             _money(item["unit_contribution"]), _money(item["monthly_contribution"])]
            for name, item in categories.items()])

    add("## 5. Break-even Analysis")
    add("")
    add(f"Break-even volume: **{_orders(float(results.get('break_even_daily_orders', math.inf)))}**. "
        f"Predicted volume: **{daily:.1f} orders/day**.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 6. Sensitivity Ranking")
    add("")
    add("Impact on monthly net profit of a +10% change in each factor:")
    add("")
    _table(lines, ["Rank", "Factor", "Change in net profit"],
           [[index + 1, name, _percent(value)]
            for index, (name, value) in enumerate(results.get("sensitivity_analysis", []))])

    add("## 7. Recommendations")
    add("")
    for suggestion in results.get("suggestions", []):
        add(f"- {suggestion}")
    add("")

    add("## 8. Validation Notes")
    add("")
    for message in validation.errors:
        add(f"- ERROR: {message}")
    for message in validation.warnings:
        add(f"- WARNING: {message}")
    for message in validation.benchmark_notes:
        add(f"- BENCHMARK: {message}")
    add("")
    return "\n".join(lines) + "\n"


def generate_md_report(project, analysis_results) -> str:
    """Write the Markdown feasibility report and break-even chart.

    ``analysis_results`` is the analyze_costs_and_profits dict, optionally merged
    with the perform_sensitivity_analysis keys. Returns the path of the .md file.
    """
    results: Dict = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    validation = validate_project(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    draw_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results, prediction, validation, chart_name)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    report_path.write_text(markdown, encoding="utf-8")
    return str(report_path)
