"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Sequence

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ..analysis.cost_analyzer import perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import Project

# <task root>/evaluation  (sibling of src/)
EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def format_payback(months: float) -> str:
    """Format a payback period, handling the never-pays-back case."""
    if not math.isfinite(months):
        return "Never (no positive monthly net profit)"
    return f"{months:.1f} months"


def _money(value: float) -> str:
    return f"{value:,.0f} CNY"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(results: Dict[str, Any], path: Path) -> None:
    price = float(results["avg_item_price"])
    variable_ratio = float(results["variable_cost_ratio"])
    fixed = float(results["monthly_fixed_cost"])
    predicted = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    candidates = [predicted * 2.0, 10.0]
    if math.isfinite(break_even):
        candidates.append(break_even * 1.5)
    x_max = max(candidates)

    steps = 100
    xs = [x_max * i / steps for i in range(steps + 1)]
    revenue = [x * DAY_FACTOR * price for x in xs]
    cost = [fixed + x * DAY_FACTOR * price * variable_ratio for x in xs]

    figure = Figure(figsize=(8, 5))
    FigureCanvasAgg(figure)
    axis = figure.add_subplot(111)
    axis.plot(xs, revenue, label="Monthly revenue")
    axis.plot(xs, cost, label="Monthly total cost")
    axis.axvline(predicted, linestyle="--", color="gray",
                 label=f"Forecast: {predicted:.1f} orders/day")
    if math.isfinite(break_even):
        axis.scatter([break_even], [break_even * DAY_FACTOR * price],
                     color="red", zorder=5, label=f"Break-even: {break_even:.1f} orders/day")
    axis.set_xlabel("Average daily orders")
    axis.set_ylabel("CNY per month")
    axis.set_title("Break-even analysis")
    axis.grid(True, alpha=0.3)
    axis.legend(loc="upper left")
    figure.tight_layout()
    figure.savefig(path, dpi=120)


DAY_FACTOR = 30


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    prediction: Dict[str, Any],
    chart_name: str,
) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    add("")

    add("## 1. Basic Information")
    add("")
    lines.extend(_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Coordinates (lat, lon)", f"{project.latitude:.6f}, {project.longitude:.6f}"],
            ["Initial investment", _money(project.initial_investment)],
        ],
    ))
    add("")

    add("## 2. Category Structure")
    add("")
    lines.extend(_table(
        ["Category", "Share of sales", "Unit contribution (CNY)"],
        [
            [name, f"{ratio * 100:.1f}%",
             f"{results.get('category_unit_contribution', {}).get(name, 0.0):.2f}"]
            for name, ratio in project.categories.items()
        ],
    ))
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    lines.extend(_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", f"{results['predicted_daily_orders']:.1f} orders/day"],
            ["Customer unit price (after subsidy)", f"{results['avg_item_price']:.2f} CNY"],
            ["Gross profit margin", f"{results['gross_profit_margin']:.1f}%"],
            ["Net profit (monthly)", _money(results["net_profit"])],
            ["Payback period", format_payback(results["payback_period_months"])],
        ],
    ))
    add("")

    add("## 4. Order Volume Forecast")
    add("")
    add("Conversion chain: exposure -> in-store conversion -> order conversion.")
    add("")
    lines.extend(_table(
        ["Step", "Value"],
        [
            ["Exposure rate (location factor)", f"{prediction['exposure_rate'] * 100:.1f}%"],
            ["Exposed customers per day", f"{prediction['exposed_customers']:.1f}"],
            ["Category match multiplier", f"{prediction['category_match']:.3f}"],
            ["In-store conversion rate", f"{prediction['in_store_conversion_rate'] * 100:.2f}%"],
            ["In-store customers per day", f"{prediction['in_store_customers']:.1f}"],
            ["Order conversion rate (price sensitivity)", f"{prediction['order_conversion_rate'] * 100:.2f}%"],
            ["Platform subsidy rate", f"{prediction['subsidy_rate'] * 100:.1f}%"],
            ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
            ["Subsidy volume multiplier", f"{prediction['subsidy_volume_multiplier']:.3f}"],
            ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
            ["Predicted average daily orders", f"{prediction['predicted_daily_orders']:.1f}"],
        ],
    ))
    add("")

    add("### Demand fluctuation curves (orders/day)")
    add("")
    curves = prediction["fluctuation_curves"]
    lines.extend(_table(
        ["Period", "Daily values"],
        [
            ["Weekday (Mon-Fri)", ", ".join(f"{v:.1f}" for v in curves["weekday"])],
            ["Weekend (Sat-Sun)", ", ".join(f"{v:.1f}" for v in curves["weekend"])],
            ["Holiday (first 3 days)", ", ".join(f"{v:.1f}" for v in curves["holiday"])],
        ],
    ))
    add("")

    add("## 5. Cost Structure (monthly)")
    add("")
    variable = results["variable_costs"]
    fixed = results["fixed_costs"]
    lines.extend(_table(
        ["Cost type", "Item", "Amount"],
        [
            ["Variable", "Ingredients", _money(variable["ingredients"])],
            ["Variable", "Packaging", _money(results["monthly_revenue"] * 0 + variable.get("packaging", 0.0))],
            ["Variable", "Platform commission", _money(variable["commission"])],
            ["Variable", "Payment/service fee", _money(variable["platform_fee"])],
            ["Fixed", "Rent", _money(fixed["rent"])],
            ["Fixed", "Core labor", _money(fixed["labor"])],
            ["Fixed", "Marketing", _money(fixed["marketing"])],
            ["Fixed", "Equipment depreciation", _money(fixed["depreciation"])],
        ],
    ))
    add("")
    add(f"- Monthly revenue: {_money(results['monthly_revenue'])}")
    add(f"- Bulk purchasing discount applied: {results['bulk_discount'] * 100:.0f}%")
    add(f"- Delivery subsidy discount applied: {results['delivery_discount'] * 100:.0f}%")
    add(f"- Contribution per order: {results['contribution_per_order']:.2f} CNY "
        f"({results['contribution_margin_ratio']:.1f}% of price)")
    add("")

    add("## 6. Break-even Analysis")
    add("")
    break_even = results["break_even_daily_orders"]
    if math.isfinite(break_even):
        margin = (results["predicted_daily_orders"] / break_even - 1.0) * 100.0 if break_even > 0 else 0.0
        add(f"- Break-even average daily orders: {break_even:.1f}")
        add(f"- Safety margin over break-even: {margin:.1f}%")
    else:
        add("- Break-even is not reachable: contribution per order is not positive.")
    add("")
    add(f"![Break-even chart]({chart_name})")
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    add("Impact of a +10% change in each factor on monthly net profit (percent of base net profit).")
    add("")
    lines.extend(_table(
        ["Rank", "Factor", "Net profit impact (%)"],
        [
            [index, name, f"{impact:+.2f}"]
            for index, (name, impact) in enumerate(results["sensitivity_analysis"], start=1)
        ],
    ))
    add("")

    add("## 8. Improvement Suggestions")
    add("")
    for index, text in enumerate(results["suggestions"], start=1):
        add(f"{index}. {text}")
    add("")

    add("## 9. Feasibility Conclusion")
    add("")
    net = results["net_profit"]
    payback = results["payback_period_months"]
    if net > 0 and math.isfinite(payback) and payback <= 36:
        verdict = "Feasible: the store is profitable and pays back within 36 months."
    elif net > 0:
        verdict = "Marginally feasible: the store is profitable but payback exceeds 36 months."
    else:
        verdict = "Not feasible under the current assumptions: monthly net profit is not positive."
    add(verdict)
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and break-even chart.

    analysis_results is the analyze_costs_and_profits dict, with or without the
    perform_sensitivity_analysis keys merged in. Returns the path of the .md file.
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    results: Dict[str, Any] = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        sensitivity = perform_sensitivity_analysis(project, results)
        results["sensitivity_analysis"] = sensitivity["sensitivity_analysis"]
        results["suggestions"] = sensitivity["suggestions"]

    prediction = predict_daily_orders(project)

    chart_name = f"{project.name}_break_even_chart.png"
    chart_path = EVALUATION_DIR / chart_name
    _draw_break_even_chart(results, chart_path)

    markdown = _build_markdown(project, results, prediction, chart_name)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
