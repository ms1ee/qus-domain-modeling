"""Feasibility report generation (Markdown) and break-even chart rendering."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    NEVER_PAYBACK_MONTHS,
    UNREACHABLE_VALUE,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.project_models import INPUT_PARAMETER_ORDER  # noqa: E402
from ..core.validation import compare_with_benchmark  # noqa: E402

logger = logging.getLogger(__name__)

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def _num(value: float) -> str:
    """Plain numeric formatting (no thousands separators)."""
    return f"{float(value):.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _payback_text(months: float) -> str:
    if months >= NEVER_PAYBACK_MONTHS:
        return "Not recoverable (no positive net profit)"
    return f"{_num(months)} months"


def _reachability(value: float) -> str:
    return "Not reachable under current assumptions" if value >= UNREACHABLE_VALUE else "Reachable"


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")
    return lines


def _save_break_even_chart(results: Dict, path: Path) -> None:
    daily = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    fixed = float(results["fixed_costs_monthly"])
    var_per_order = float(results["variable_cost_per_order"])
    break_even = float(results["break_even_daily_orders"])

    if break_even < UNREACHABLE_VALUE:
        x_max = max(daily * 2.0, break_even * 1.5, 10.0)
    else:
        x_max = max(daily * 2.0, 10.0)

    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    cost = [fixed + x * DAYS_PER_MONTH * var_per_order for x in xs]

    figure = Figure(figsize=(8, 5))
    FigureCanvasAgg(figure)
    axis = figure.add_subplot(111)
    axis.plot(xs, revenue, label="Monthly revenue")
    axis.plot(xs, cost, label="Monthly total cost")
    if break_even < UNREACHABLE_VALUE and break_even <= x_max:
        axis.axvline(break_even, linestyle="--", color="gray", label="Break-even point")
        axis.scatter([break_even], [fixed + break_even * DAYS_PER_MONTH * var_per_order], zorder=5)
    axis.set_xlabel("Average daily orders")
    axis.set_ylabel("Monthly amount")
    axis.set_title("Break-even analysis")
    axis.legend()
    axis.grid(True, alpha=0.3)
    figure.tight_layout()
    figure.savefig(path, dpi=120)


def _feasibility_verdict(results: Dict) -> str:
    net_profit = float(results.get("net_profit", 0.0))
    payback = float(results.get("payback_period_months", NEVER_PAYBACK_MONTHS))
    if net_profit > 0 and payback <= 24:
        return "Feasible (positive net profit, payback within 24 months)"
    if net_profit > 0:
        return "Conditionally feasible (positive net profit, payback above 24 months)"
    return "Not feasible under current assumptions (monthly net profit not positive)"


def _build_markdown(project, results: Dict, prediction: Dict, generated_at: datetime) -> str:
    lines: List[str] = []
    add = lines.append

    add(f"# Store Feasibility Analysis Report: {project.name}")
    add("")

    add("## 1. Basic Information")
    add("")
    lines += _table(
        ["Item", "Value"],
        [
            ["Store name", project.name],
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Initial investment", _num(project.initial_investment)],
            ["Generated at", f"{generated_at:%Y-%m-%d %H:%M:%S}"],
        ],
    )

    add("## 2. Category Composition")
    add("")
    lines += _table(
        ["Category", "Proportion", "Influence factor"],
        [
            [name, _pct(ratio), f"{project.category_influence.get(name, 1.0):.2f}"]
            for name, ratio in project.categories.items()
        ],
    )

    add("## 3. Order Volume Forecast")
    add("")
    lines += _table(
        ["Metric", "Value"],
        [
            ["Exposure (customers)", _num(prediction["exposure"])],
            ["Category match factor", f"{prediction['category_match_factor']:.3f}"],
            ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
            ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
            ["Platform subsidy rate", _pct(prediction["subsidy_rate"])],
            ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
            ["Average daily orders", _num(prediction["average_daily_orders"])],
            ["Decomposition method", prediction["decomposition_method"]],
        ],
    )
    add("### Time-period volume curves")
    add("")
    curve_rows = []
    for period_type, curve in prediction["volume_curves"].items():
        points = ", ".join(_num(v) for v in curve["data_points"])
        curve_rows.append([period_type, f"{curve['index']:.3f}", points])
    lines += _table(["Period", "Index vs. average", "4-week data points (orders/day)"], curve_rows)

    add("## 4. Key Performance Indicators")
    add("")
    gross_margin = float(results["gross_profit_margin"])
    payback_value = float(results["payback_period_months"])
    lines += _table(
        ["KPI", "Value", "Benchmark check"],
        [
            ["Average daily orders", _num(results["predicted_daily_orders"]), "-"],
            ["Customer unit price", _num(results["avg_item_price"]), "-"],
            ["Gross profit margin", _pct(gross_margin),
             compare_with_benchmark("gross_profit_margin", gross_margin)],
            ["Net profit (monthly)", _num(results["net_profit"]), "-"],
            ["Payback period", _payback_text(payback_value),
             compare_with_benchmark("payback_period_months", payback_value)
             if payback_value < NEVER_PAYBACK_MONTHS else "-"],
        ],
    )
    add("### KPI values at full precision")
    add("")
    lines += _table(
        ["KPI", "Raw value"],
        [
            ["predicted_daily_orders", str(results["predicted_daily_orders"])],
            ["avg_item_price", str(results["avg_item_price"])],
            ["gross_profit_margin", str(gross_margin)],
            ["net_profit", str(results["net_profit"])],
            ["payback_period_months", str(payback_value)],
        ],
    )

    add("## 5. Cost Structure")
    add("")
    breakdown = results["cost_breakdown"]
    lines += _table(
        ["Cost item", "Behavior", "Monthly amount"],
        [
            ["Ingredients", "Variable", _num(breakdown["ingredient_monthly"])],
            ["Packaging", "Variable", _num(breakdown["packaging_monthly"])],
            ["Commission", "Variable", _num(breakdown["commission_monthly"])],
            ["Platform fee", "Variable", _num(breakdown["platform_fee_monthly"])],
            ["Rent", "Fixed", _num(breakdown["rent_monthly"])],
            ["Core personnel salaries", "Fixed", _num(breakdown["labor_monthly"])],
            ["Promotional expenses", "Fixed", _num(breakdown["marketing_monthly"])],
            ["Equipment depreciation", "Fixed", _num(breakdown["depreciation_monthly"])],
        ],
    )
    lines += _table(
        ["Metric", "Value"],
        [
            ["Ingredient bulk-purchase discount applied", _pct(results["tier_discount"])],
            ["Contribution per order", _num(results["contribution_per_order"])],
            ["Contribution margin rate", _pct(results["contribution_margin_rate"])],
        ],
    )
    category_rows = [[name, _num(value)] for name, value in results["category_unit_contribution"].items()]
    lines += _table(["Category", "Unit contribution"], category_rows)

    add("## 6. Break-even Analysis")
    add("")
    be_orders = float(results["break_even_daily_orders"])
    be_revenue = float(results["break_even_revenue_monthly"])
    lines += _table(
        ["Metric", "Value", "Status"],
        [
            ["Monthly fixed costs", _num(results["fixed_costs_monthly"]), "-"],
            ["Variable cost per order", _num(results["variable_cost_per_order"]), "-"],
            ["Break-even daily orders", _num(be_orders), _reachability(be_orders)],
            ["Break-even monthly revenue", _num(be_revenue), _reachability(be_revenue)],
            ["Margin of safety", _pct(results["margin_of_safety"]), "-"],
        ],
    )
    add("### Break-even values at full precision")
    add("")
    lines += _table(
        ["Metric", "Raw value"],
        [
            ["break_even_daily_orders", str(be_orders)],
            ["break_even_revenue_monthly", str(be_revenue)],
        ],
    )

    sensitivity = results.get("sensitivity_analysis", [])
    add("## 7. Sensitivity Ranking (by impact on net profit)")
    add("")
    lines += _table(
        ["Rank", "Parameter", "Net profit impact (+/-10%)"],
        [[i + 1, name, _num(impact)] for i, (name, impact) in enumerate(sensitivity)],
    )

    add("## 8. Key Factors Affecting Profitability")
    add("")
    top_names = [name for name, _ in sensitivity[:5]]
    order_index = {name: i for i, name in enumerate(INPUT_PARAMETER_ORDER)}
    ordered_factors = sorted(top_names, key=lambda n: order_index.get(n, len(order_index)))
    impact_map = dict(sensitivity)
    lines += _table(
        ["Input order", "Parameter", "Net profit impact (+/-10%)"],
        [
            [order_index.get(name, len(order_index)) + 1, name, _num(impact_map.get(name, 0.0))]
            for name in ordered_factors
        ],
    )

    add("## 9. Improvement Suggestions")
    add("")
    suggestion_rows = []
    for index, suggestion in enumerate(results.get("suggestions", []), start=1):
        suggestion_rows.append([index, suggestion])
    lines += _table(["No.", "Suggestion"], suggestion_rows)

    add("## 10. Conclusion")
    add("")
    lines += _table(["Verdict"], [[_feasibility_verdict(results)]])
    return "\n".join(lines)


def generate_md_report(project, analysis_results) -> str:
    """Write a feasibility report in Markdown and return its path.

    The break-even chart is written to ``EVALUATION_DIR`` but the Markdown
    report itself contains text and tables only (break-even values as numbers).
    Chart rendering failures are logged and do not prevent the report export.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, analysis_results))

    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    try:
        _save_break_even_chart(results, chart_path)
    except Exception as exc:  # chart is auxiliary; the Markdown report must still be produced
        logger.warning("Break-even chart could not be rendered: %s", exc)

    report_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    text = _build_markdown(project, results, prediction, datetime.now())
    report_path.write_text(text, encoding="utf-8")
    return str(report_path)
