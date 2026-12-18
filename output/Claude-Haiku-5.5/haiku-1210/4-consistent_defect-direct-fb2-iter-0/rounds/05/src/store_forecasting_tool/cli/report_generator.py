"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    DELIVERY_SUBSIDY_THRESHOLD,
    PAYBACK_BENCHMARK_MONTHS,
    SENSITIVITY_FACTORS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..analysis.time_series import get_fluctuation_curves  # noqa: E402
from ..core.project_models import Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

ANALYSIS_DATA_KEYS: Tuple[str, ...] = (
    "predicted_daily_orders",
    "avg_item_price",
    "gross_profit_margin",
    "net_profit",
    "payback_period_months",
    "daily_revenue",
    "monthly_revenue",
    "monthly_gross_profit",
    "monthly_variable_cost",
    "monthly_fixed_cost",
    "variable_cost_per_order",
    "contribution_per_order",
    "contribution_margin",
    "break_even_daily_orders",
    "break_even_monthly_revenue",
    "margin_of_safety",
)


def _money(value: float) -> str:
    return f"{value:.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _orders(value: float) -> str:
    return f"{value:.2f}" if math.isfinite(value) else "Not reachable (contribution <= 0)"


def _payback(value: float) -> str:
    return f"{value:.2f} months" if math.isfinite(value) else "Never pays back"


def _table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> List[str]:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _draw_break_even_chart(project: Project, results: Dict[str, Any], path: Path) -> None:
    price = float(results["avg_item_price"])
    variable = float(results["variable_cost_per_order"])
    fixed = float(results["monthly_fixed_cost"])
    orders = float(results["predicted_daily_orders"])
    break_even = float(results["break_even_daily_orders"])
    finite_be = math.isfinite(break_even)

    x_max = max(orders * 1.8, break_even * 1.5 if finite_be else 0.0, 100.0)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [price * x * DAYS_PER_MONTH for x in xs]
    costs = [fixed + variable * x * DAYS_PER_MONTH for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue")
    ax.plot(xs, costs, label="Monthly total cost")
    ax.axvline(orders, color="green", linestyle=":", label=f"Forecast orders ({orders:.0f}/day)")
    if finite_be:
        ax.scatter(
            [break_even],
            [price * break_even * DAYS_PER_MONTH],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.0f}/day)",
        )
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _entry_index(name: str) -> int:
    return SENSITIVITY_FACTORS.index(name) if name in SENSITIVITY_FACTORS else len(SENSITIVITY_FACTORS)


def _full_precision(value: Any) -> str:
    if isinstance(value, float):
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        return repr(value)
    return str(value)


def _build_markdown(
    project: Project,
    results: Dict[str, Any],
    prediction: Dict[str, Any],
    curves: Dict[str, Any],
    ranking: List[Tuple[str, float]],
    entry_order: List[Tuple[str, float]],
    suggestions: List[str],
) -> List[str]:
    a = results
    lines: List[str] = [
        f"# Feasibility Analysis Report: {project.name}",
        "",
        "This report contains text and tables only. Monetary values use the project currency. "
        f"Profit and cost figures are monthly ({DAYS_PER_MONTH} operating days per month) unless stated otherwise.",
        "",
        "## 1. Project Overview",
        "",
        f"The project is located in {project.city}, {project.area}, a {project.business_circle_type} business circle.",
        "",
    ]
    lines += _table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Area (region)", project.area],
            ["Business circle type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["Initial investment", _money(project.initial_investment)],
        ],
    )
    lines += ["", "### Category composition", ""]
    lines += _table(["Category", "Share"], [[k, _pct(v)] for k, v in project.categories.items()])

    lines += [
        "",
        "## 2. Order Volume Forecast",
        "",
        f"The forecast predicts an average of {prediction['predicted_daily_orders']:.2f} orders per day "
        f"at a customer unit price of {_money(prediction['customer_unit_price'])}.",
        "",
    ]
    lines += _table(
        ["Forecast step", "Value"],
        [
            ["Exposure (location-adjusted visitors per day)", f"{prediction['exposure_visitors']:.2f}"],
            ["Category factor", f"{prediction['category_factor']:.3f}"],
            ["In-store conversion rate", _pct(prediction["in_store_conversion"])],
            ["Visitors entering the store per day", f"{prediction['visitors_entering_store']:.2f}"],
            ["Platform subsidy rate", _pct(prediction["subsidy_rate"])],
            ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
            ["Demand lift from subsidy", f"{prediction['demand_lift']:.3f}"],
            ["Customer unit price", _money(prediction["customer_unit_price"])],
            ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
            ["Predicted average daily orders", f"{prediction['predicted_daily_orders']:.2f}"],
        ],
    )
    lines += ["", "### Order fluctuation by day type", ""]
    lines += _table(
        ["Day type", "Factor", "Orders per day"],
        [
            ["Weekday (Mon-Fri)", f"{curves['weekday']:.3f}", f"{prediction['weekday_orders']:.2f}"],
            ["Weekend (Sat-Sun)", f"{curves['weekend']:.3f}", f"{prediction['weekend_orders']:.2f}"],
            ["Holiday", f"{curves['holiday']:.3f}", f"{prediction['holiday_orders']:.2f}"],
        ],
    )

    lines += [
        "",
        "## 3. Cost Structure and Profitability",
        "",
        "Fixed costs (rent, salaries, promotions and depreciation) are separated from variable costs "
        "(ingredients, packaging, commission and platform fees).",
        "",
    ]
    lines += _table(
        ["Metric", "Value"],
        [
            ["Daily revenue", _money(a["daily_revenue"])],
            ["Monthly revenue", _money(a["monthly_revenue"])],
            ["Monthly gross profit", _money(a["monthly_gross_profit"])],
            ["Monthly variable cost", _money(a["monthly_variable_cost"])],
            ["Monthly fixed cost (incl. depreciation)", _money(a["monthly_fixed_cost"])],
            ["Monthly net profit", _money(a["net_profit"])],
            ["Ingredient tier multiplier", f"{a['ingredient_tier_multiplier']:.2f}"],
            ["Delivery subsidy applied", "Yes" if a["delivery_subsidy_applied"] else "No"],
        ],
    )
    lines += ["", "### Per-order variable cost and contribution", ""]
    per_order = a["per_order_costs"]
    lines += _table(
        ["Item", "Amount per order"],
        [
            ["Ingredients", _money(per_order["ingredients"])],
            ["Packaging", _money(per_order["packaging"])],
            ["Commission", _money(per_order["commission"])],
            ["Platform fee", _money(per_order["platform_fee"])],
            ["Total variable cost", _money(a["variable_cost_per_order"])],
            ["Contribution per order", _money(a["contribution_per_order"])],
            ["Contribution margin", _pct(a["contribution_margin"])],
        ],
    )
    lines += ["", "### Fixed cost detail (monthly)", ""]
    lines += _table(
        ["Item", "Amount"],
        [
            ["Rent", _money(a["monthly_rent"])],
            ["Core personnel salaries", _money(a["monthly_labor_cost"])],
            ["Promotional expenses", _money(a["monthly_marketing_cost"])],
            ["Equipment depreciation (36 months)", _money(a["depreciation_monthly"])],
            ["Total fixed cost", _money(a["monthly_fixed_cost"])],
        ],
    )

    lines += [
        "",
        "## 4. Key Performance Indicators",
        "",
        f"Average daily order volume is {a['predicted_daily_orders']:.2f}, customer unit price is "
        f"{_money(a['avg_item_price'])}, gross profit margin is {_pct(a['gross_profit_margin'])} "
        f"({a['gross_profit_margin']:.4f}), net profit is {_money(a['net_profit'])} per month, and the "
        f"payback period is {_payback(a['payback_period_months'])}.",
        "",
    ]
    lines += _table(
        ["KPI", "Value"],
        [
            ["Average daily order volume", f"{a['predicted_daily_orders']:.2f}"],
            ["Customer unit price", _money(a["avg_item_price"])],
            ["Gross profit margin", f"{_pct(a['gross_profit_margin'])} ({a['gross_profit_margin']:.4f})"],
            ["Net profit (monthly)", _money(a["net_profit"])],
            ["Payback period", _payback(a["payback_period_months"])],
        ],
    )

    be_revenue = a["break_even_monthly_revenue"]
    lines += [
        "",
        "## 5. Break-even Analysis",
        "",
        f"The break-even point is {_orders(a['break_even_daily_orders'])} orders per day, against a "
        f"forecast of {a['predicted_daily_orders']:.2f} orders per day "
        f"(margin of safety {_pct(a['margin_of_safety'])}).",
        "",
    ]
    lines += _table(
        ["Metric", "Value"],
        [
            ["Break-even daily orders", _orders(a["break_even_daily_orders"])],
            ["Break-even monthly revenue", _money(be_revenue) if math.isfinite(be_revenue) else "Not reachable"],
            ["Forecast daily orders", f"{a['predicted_daily_orders']:.2f}"],
            ["Margin of safety", _pct(a["margin_of_safety"])],
            ["Contribution per order", _money(a["contribution_per_order"])],
            ["Monthly fixed cost", _money(a["monthly_fixed_cost"])],
        ],
    )

    lines += [
        "",
        "## 6. Sensitivity Analysis",
        "",
        "The key factors affecting profitability are listed below in parameter entry order, "
        "followed by the ranking by degree of impact.",
        "",
        "### 6.1 Key factors affecting profitability (in parameter entry order)",
        "",
    ]
    lines += _table(
        ["Factor", "Net profit change for +10% (%)"],
        [[name, f"{value:+.2f}"] for name, value in entry_order],
    )
    lines += ["", "### 6.2 Sensitivity ranking (by degree of impact)", ""]
    lines += _table(
        ["Rank", "Factor", "Net profit change for +10% (%)", "Absolute impact (%)"],
        [
            [i + 1, name, f"{value:+.2f}", f"{abs(value):.2f}"]
            for i, (name, value) in enumerate(ranking)
        ],
    )

    lines += ["", "## 7. Improvement Suggestions", ""]
    for i, text in enumerate(suggestions, start=1):
        lines.append(f"{i}. {text}")

    lines += ["", "## 8. Feasibility Conclusion", ""]
    net = a["net_profit"]
    payback = a["payback_period_months"]
    if net > 0 and math.isfinite(payback) and payback <= PAYBACK_BENCHMARK_MONTHS:
        conclusion = (
            f"The project is feasible under current assumptions: monthly net profit is "
            f"{_money(net)} and the payback period is {payback:.2f} months, within the "
            f"{PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark."
        )
    elif net > 0:
        conclusion = (
            f"The project is marginally feasible: monthly net profit is {_money(net)}, but the "
            f"payback period ({_payback(payback)}) exceeds the {PAYBACK_BENCHMARK_MONTHS:.0f}-month benchmark."
        )
    else:
        conclusion = (
            f"The project is not feasible under current assumptions: monthly net profit is "
            f"{_money(net)}. Increase daily orders above break-even or reduce costs."
        )
    lines.append(conclusion)
    lines.append("")
    lines.append(
        f"Delivery subsidy threshold: {DELIVERY_SUBSIDY_THRESHOLD} daily orders. "
        f"Forecast daily orders: {a['predicted_daily_orders']:.2f}."
    )

    lines += ["", "## 9. Analysis Data (full precision)", ""]
    lines += _table(
        ["Key", "Value"],
        [[key, _full_precision(a[key])] for key in ANALYSIS_DATA_KEYS if key in a],
    )
    return lines


def generate_md_report(project: Project, analysis_results: dict) -> str:
    """Write the Markdown feasibility report and break-even chart.

    Returns the path of the written .md file as a string. The chart is written to
    EVALUATION_DIR / f"{project.name}_break_even_chart.png".
    """
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    pairs = [(str(n), float(v)) for n, v in results["sensitivity_analysis"]]
    ranking = sorted(pairs, key=lambda pair: abs(pair[1]), reverse=True)
    entry_order = sorted(pairs, key=lambda pair: _entry_index(pair[0]))
    suggestions = list(results["suggestions"])

    # Forecast figures shown in the report must agree with the analysis results.
    curves = get_fluctuation_curves()
    prediction = dict(predict_daily_orders(project))
    orders = float(results["predicted_daily_orders"])
    prediction["predicted_daily_orders"] = orders
    prediction["customer_unit_price"] = float(results["avg_item_price"])
    prediction["weekday_orders"] = orders * curves["weekday"]
    prediction["weekend_orders"] = orders * curves["weekend"]
    prediction["holiday_orders"] = orders * curves["holiday"]

    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _draw_break_even_chart(project, results, chart_path)

    md_lines = _build_markdown(
        project, results, prediction, curves, ranking, entry_order, suggestions
    )
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return str(md_path)
