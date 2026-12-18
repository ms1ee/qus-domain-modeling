"""Break-even chart and Markdown feasibility report generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ..analysis.cost_analyzer import perform_sensitivity_analysis
from ..analysis.prediction_engine import predict_daily_orders
from ..core.project_models import Project

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

REQUIRED_SENSITIVITY_KEYS = ("sensitivity_analysis", "suggestions", "key_factors")

COST_ITEM_LABELS: Dict[str, str] = {
    "rent": "Rent",
    "equipment_depreciation": "Equipment depreciation",
    "core_personnel_salary": "Core personnel salaries",
    "promotion": "Promotional expenses",
    "ingredients": "Ingredients",
    "packaging": "Packaging",
    "commission": "Commissions",
    "platform_fee": "Platform / delivery fees",
}

FLUCTUATION_PERIODS = ("weekday", "weekend", "holiday")
FLUCTUATION_SLOTS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _fmt_money(value: float) -> str:
    return f"{float(value):,.2f}" if _finite(value) else "N/A"


def _fmt_pct(value: float) -> str:
    return f"{float(value) * 100:.2f}%" if _finite(value) else "N/A"


def _fmt_num(value: float) -> str:
    return f"{float(value):,.2f}" if _finite(value) else "N/A"


def _fmt_months(value: float) -> str:
    return f"{float(value):.1f}" if _finite(value) else "never pays back"


def _complete_results(project: Project, analysis_results: Mapping[str, Any]) -> Dict[str, Any]:
    """Return a copy of the results that always contains sensitivity and fluctuation data."""
    results: Dict[str, Any] = dict(analysis_results)
    if not all(key in results for key in REQUIRED_SENSITIVITY_KEYS):
        results.update(perform_sensitivity_analysis(project, results))
    if "fluctuation_curves" not in results:
        prediction = predict_daily_orders(project)
        results["fluctuation_curves"] = prediction["fluctuation_curves"]
    return results


def save_break_even_chart(project: Project, results: Mapping[str, Any], path: Path) -> Path:
    """Plot revenue and total cost against daily order volume and save the chart as PNG."""
    price = float(results["avg_item_price"])
    fixed_daily = float(results["monthly_fixed_cost"]) / 30.0
    variable_per_order = float(results["variable_cost_per_order"])
    current_orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])

    upper = max(current_orders * 1.5, 10.0)
    if _finite(break_even):
        upper = max(upper, break_even * 1.5)
    upper *= 1.2

    xs = [upper * i / 100.0 for i in range(101)]
    revenue = [price * x for x in xs]
    total_cost = [fixed_daily + variable_per_order * x for x in xs]

    figure = Figure(figsize=(8, 5))
    FigureCanvasAgg(figure)
    axis = figure.add_subplot(111)
    axis.plot(xs, revenue, label="Daily revenue")
    axis.plot(xs, total_cost, label="Daily total cost")
    if _finite(break_even):
        axis.axvline(break_even, linestyle="--", color="tab:red", label="Break-even orders")
    axis.axvline(current_orders, linestyle=":", color="tab:green", label="Predicted orders")
    axis.set_xlabel("Daily orders")
    axis.set_ylabel("Daily amount")
    axis.set_title(f"Break-even analysis: {project.name}")
    axis.legend()
    axis.grid(True, alpha=0.3)
    figure.tight_layout()

    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=120)
    return path


def _table(headers: List[str], rows: List[List[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _summary_paragraphs(project: Project, results: Mapping[str, Any]) -> List[str]:
    """Plain-text summary that restates the key metrics in running prose."""
    payback = _fmt_months(results["payback_period_months"])
    if payback != "never pays back":
        payback = f"{payback} months"
    break_even = results["break_even_daily_orders"]
    break_even_text = (
        f"{_fmt_num(break_even)} orders per day"
        if _finite(break_even)
        else "not reachable at current prices and costs"
    )
    key_factor_names = ", ".join(f["name"] for f in results.get("key_factors", []))
    curves = results.get("fluctuation_curves", {})
    curve_text = "; ".join(
        f"{period} average {_fmt_num(sum(values) / len(values) if values else 0.0)} orders per day"
        for period, values in curves.items()
    )
    return [
        (
            f"For the store {project.name} in {project.city}, the average daily order volume is "
            f"{_fmt_num(results['predicted_daily_orders'])} orders, the customer unit price is "
            f"{_fmt_num(results['avg_item_price'])}, the gross profit margin is "
            f"{_fmt_pct(results['gross_profit_margin'])}, the net profit is "
            f"{_fmt_money(results['net_profit'])} per month, and the payback period is {payback}."
        ),
        (
            "The order volume fluctuation curves for weekday, weekend and holiday periods give "
            f"{curve_text}."
        ),
        (
            "The break-even analysis shows a break-even volume of "
            f"{break_even_text}. The sensitivity rankings order the factors by degree of impact "
            "on profitability."
        ),
        (
            "The key factors affecting profitability, listed in the fixed input order, are: "
            f"{key_factor_names}."
        ),
        (
            "Fixed costs include rent, equipment depreciation, core personnel salaries and "
            "promotional expenses; variable costs include ingredients, packaging, commissions and "
            "platform fees. Tiered cost structures apply ingredient discounts for bulk purchasing "
            "and delivery subsidies once order thresholds are reached."
        ),
        (
            f"Platform subsidy rate is {_fmt_pct(project.platform_subsidy_rate)} with a price "
            f"elasticity coefficient of {_fmt_num(project.price_elasticity)}, and the category "
            f"influence factor is {_fmt_num(project.category_influence_factor)}."
        ),
    ]


def _build_markdown(project: Project, analysis_results: Mapping[str, Any]) -> str:
    results = _complete_results(project, analysis_results)

    lines: List[str] = []
    lines.append(f"# Feasibility Analysis Report: {project.name}")
    lines.append("")
    lines.append(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")

    lines.append("## 0. Summary")
    lines.append("")
    for paragraph in _summary_paragraphs(project, results):
        lines.append(paragraph)
        lines.append("")

    lines.append("## 1. Store Profile")
    lines.append("")
    category_text = "; ".join(
        f"{name} {value * 100:.1f}%" for name, value in project.categories.items()
    )
    lines.extend(
        _table(
            ["Item", "Value"],
            [
                ["City", project.city],
                ["Region", project.area],
                ["Business district type", project.business_circle_type],
                ["Longitude", f"{project.longitude:.6f}"],
                ["Latitude", f"{project.latitude:.6f}"],
                ["Category composition", category_text],
                ["Platform subsidy rate", _fmt_pct(project.platform_subsidy_rate)],
                ["Price elasticity coefficient", _fmt_num(project.price_elasticity)],
                ["Category influence factor", _fmt_num(project.category_influence_factor)],
            ],
        )
    )
    lines.append("")

    lines.append("## 2. Key Performance Indicators")
    lines.append("")
    lines.extend(
        _table(
            ["KPI", "Value", "Unit"],
            [
                ["Average daily order volume", _fmt_num(results["predicted_daily_orders"]), "orders/day"],
                ["Customer unit price", _fmt_num(results["avg_item_price"]), "per order"],
                ["Gross profit margin", _fmt_pct(results["gross_profit_margin"]), "% of revenue"],
                ["Net profit", _fmt_money(results["net_profit"]), "per month"],
                ["Payback period", _fmt_months(results["payback_period_months"]), "months"],
                ["Monthly revenue", _fmt_money(results["monthly_revenue"]), "per month"],
            ],
        )
    )
    lines.append("")

    lines.append("### 2.1 Order volume fluctuation curves")
    lines.append("")
    curves = results.get("fluctuation_curves", {})
    curve_rows = []
    for period in FLUCTUATION_PERIODS:
        values = curves.get(period, [])
        curve_rows.append([period] + [_fmt_num(v) for v in values])
    lines.extend(_table(["Period"] + list(FLUCTUATION_SLOTS), curve_rows))
    lines.append("")

    lines.append("## 3. Cost Structure")
    lines.append("")
    lines.append("### 3.1 Fixed costs")
    lines.append("")
    fixed_rows = []
    variable_rows = []
    for item in results.get("cost_items", []):
        label = COST_ITEM_LABELS.get(item["name"], item["name"])
        row = [label, _fmt_money(item["amount"])]
        if item["cost_type"] == "fixed":
            fixed_rows.append(row)
        else:
            variable_rows.append(row)
    fixed_rows.append(["Total fixed costs", _fmt_money(results["monthly_fixed_cost"])])
    lines.extend(_table(["Cost item", "Monthly amount"], fixed_rows))
    lines.append("")
    lines.append("### 3.2 Variable costs")
    lines.append("")
    variable_rows.append(["Total variable costs", _fmt_money(results["monthly_variable_cost"])])
    lines.extend(_table(["Cost item", "Monthly amount"], variable_rows))
    lines.append("")
    lines.append(
        f"Applied tiers: ingredient bulk discount {_fmt_pct(results.get('ingredient_discount', 0.0))}, "
        f"delivery fee subsidy {_fmt_pct(results.get('delivery_fee_discount', 0.0))}."
    )
    lines.append("")

    lines.append("## 4. Contribution Margin")
    lines.append("")
    lines.extend(
        _table(
            ["Metric", "Value"],
            [
                ["Variable cost per order", _fmt_num(results["variable_cost_per_order"])],
                ["Unit contribution per order", _fmt_num(results["contribution_per_order"])],
                ["Contribution margin rate", _fmt_pct(results["contribution_margin_rate"])],
            ],
        )
    )
    lines.append("")
    category_rows = [
        [name, _fmt_money(value)]
        for name, value in results.get("category_contribution", {}).items()
    ]
    if category_rows:
        lines.extend(_table(["Category", "Monthly gross contribution"], category_rows))
        lines.append("")

    lines.append("## 5. Break-even Analysis")
    lines.append("")
    current = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    safety = (current - break_even) / current if _finite(break_even) and current > 0 else float("nan")
    lines.extend(
        _table(
            ["Metric", "Value"],
            [
                ["Monthly fixed cost", _fmt_money(results["monthly_fixed_cost"])],
                ["Break-even daily orders", _fmt_num(break_even)],
                ["Break-even daily revenue", _fmt_money(results["break_even_daily_revenue"])],
                ["Predicted daily orders", _fmt_num(current)],
                ["Margin of safety", _fmt_pct(safety)],
            ],
        )
    )
    lines.append("")

    sensitivity = results.get("sensitivity_analysis", [])
    lines.append("## 6. Sensitivity Ranking")
    lines.append("")
    lines.append("Impact is the absolute change in monthly net profit when a factor rises by 10%.")
    lines.append("")
    lines.extend(
        _table(
            ["Rank", "Factor", "Impact on monthly net profit"],
            [
                [str(rank), name, _fmt_money(impact)]
                for rank, (name, impact) in enumerate(sensitivity, start=1)
            ],
        )
    )
    lines.append("")

    key_factors = results.get("key_factors", [])
    lines.append("## 7. Key Factors Affecting Profitability (in input order)")
    lines.append("")
    lines.extend(
        _table(
            ["Input order", "Factor", "Impact", "Sensitivity rank"],
            [
                [str(f["input_order"] + 1), f["name"], _fmt_money(f["impact"]), str(f["rank"])]
                for f in key_factors
            ],
        )
    )
    lines.append("")

    lines.append("## 8. Improvement Suggestions")
    lines.append("")
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        lines.append(f"{index}. {suggestion}")
    lines.append("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Mapping[str, Any]) -> str:
    """Write the Markdown feasibility report and the break-even chart.

    ``analysis_results`` is the output of ``analyze_costs_and_profits``, optionally
    merged with the output of ``perform_sensitivity_analysis``. Returns the path
    of the written Markdown file.
    """
    results = _complete_results(project, analysis_results)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    save_break_even_chart(project, results, chart_path)

    markdown = _build_markdown(project, results)
    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    with open(report_path, "w", encoding="utf-8") as handle:
        handle.write(markdown)
    return str(report_path)
