"""Break-even chart and Markdown feasibility report generation."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    PAYBACK_BENCHMARK_MONTHS,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import category_shares, predict_daily_orders  # noqa: E402
from ..core.project_models import FACTOR_LABELS, SENSITIVITY_FACTORS, Project  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"

SCENARIO_MULTIPLIERS = (0.50, 0.75, 1.00, 1.25, 1.50)
KEY_FACTOR_COUNT = 5


def _money(value: float) -> str:
    return f"{value:,.2f}" if math.isfinite(value) else "N/A"


def _orders(value: float) -> str:
    return f"{value:,.1f}" if math.isfinite(value) else "N/A (no positive contribution)"


def _pct(value: float) -> str:
    return f"{value:.2%}"


def _months(value: float) -> str:
    return f"{value:.1f} months" if math.isfinite(value) else "Never pays back"


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> List[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join("---" for _ in headers) + "|",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _plot_break_even(project: Project, results: Dict[str, object], path: Path) -> None:
    orders = float(results["predicted_daily_orders"])
    price = float(results["avg_item_price"])
    contribution = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    break_even = float(results["break_even_orders_per_day"])

    x_max = max(orders * 2.0, 10.0)
    if math.isfinite(break_even):
        x_max = max(x_max, break_even * 1.5)
    xs = [x_max * i / 100.0 for i in range(101)]
    revenue = [x * DAYS_PER_MONTH * price for x in xs]
    variable_per_order = price - contribution
    cost = [fixed + x * DAYS_PER_MONTH * variable_per_order for x in xs]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(xs, revenue, label="Monthly revenue", color="tab:blue")
    ax.plot(xs, cost, label="Monthly total cost", color="tab:orange")
    if math.isfinite(break_even):
        ax.axvline(break_even, linestyle="--", color="gray")
        ax.scatter(
            [break_even],
            [break_even * DAYS_PER_MONTH * price],
            color="red",
            zorder=5,
            label=f"Break-even ({break_even:.1f} orders/day)",
        )
    ax.axvline(orders, linestyle=":", color="green", label=f"Predicted ({orders:.1f} orders/day)")
    ax.set_xlabel("Daily orders")
    ax.set_ylabel("Monthly amount")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def _verdict(results: Dict[str, object]) -> str:
    net = float(results["net_profit"])
    payback = float(results["payback_period_months"])
    if net > 0 and math.isfinite(payback) and payback <= PAYBACK_BENCHMARK_MONTHS:
        return "Feasible: profitable with payback within the 24-month benchmark."
    if net > 0 and math.isfinite(payback):
        return "Conditionally feasible: profitable, but payback exceeds the 24-month benchmark."
    return "Not feasible under current assumptions: monthly net profit is not positive."


def _build_markdown(project: Project, results: Dict[str, object], prediction: Dict[str, object]) -> str:
    lines: List[str] = []
    add = lines.append

    price = float(results["avg_item_price"])
    orders = float(results["predicted_daily_orders"])
    contribution = float(results["contribution_per_order"])
    fixed = float(results["monthly_fixed_costs"])
    break_even = float(results["break_even_orders_per_day"])
    revenue = float(results["monthly_revenue"])

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add("## 1. Store Profile")
    add("")
    lines += _md_table(
        ["Item", "Value"],
        [
            ["City", project.city],
            ["Region", project.area],
            ["Business district type", project.business_circle_type],
            ["Longitude", f"{project.longitude:.6f}"],
            ["Latitude", f"{project.latitude:.6f}"],
            ["List item price", _money(project.avg_item_price)],
            ["Daily customer flow", f"{project.daily_customers:,.0f}"],
            ["Order conversion rate (base)", _pct(project.conversion_rate)],
            ["Initial investment", _money(project.initial_investment)],
        ],
    )
    add("")

    add("## 2. Category Composition")
    add("")
    shares = category_shares(project.categories)
    lines += _md_table(
        ["Category", "Share"],
        [[name, _pct(share)] for name, share in sorted(shares.items(), key=lambda kv: -kv[1])],
    )
    add("")

    add("## 3. Key Performance Indicators")
    add("")
    lines += _md_table(
        ["Indicator", "Value"],
        [
            ["Average daily orders", _orders(orders)],
            ["Customer unit price (after subsidy)", _money(price)],
            ["Gross profit margin", _pct(float(results["gross_profit_margin"]))],
            ["Monthly net profit", _money(float(results["net_profit"]))],
            ["Payback period", _months(float(results["payback_period_months"]))],
        ],
    )
    add("")
    add(f"**Feasibility verdict:** {_verdict(results)}")
    add("")

    add("## 4. Order Volume Forecast")
    add("")
    lines += _md_table(
        ["Stage", "Value"],
        [
            ["Exposure (daily customer flow x location factor)", f"{float(prediction['exposure']):,.1f}"],
            ["In-store conversion (category match)", _pct(float(prediction["in_store_conversion"]))],
            ["Order conversion (price sensitivity)", _pct(float(prediction["order_conversion"]))],
            ["Platform subsidy rate", _pct(float(prediction["subsidy_rate"]))],
            ["Price elasticity", f"{float(prediction['price_elasticity']):.2f}"],
            ["Demand change from subsidy", _pct(float(prediction["demand_change"]))],
        ],
    )
    add("")
    curves = prediction["fluctuation_curves"]
    lines += _md_table(
        ["Day type", "Average daily orders"],
        [
            ["Weekday", f"{float(curves['weekday']):,.1f}"],
            ["Weekend", f"{float(curves['weekend']):,.1f}"],
            ["Holiday", f"{float(curves['holiday']):,.1f}"],
        ],
    )
    add("")

    add("## 5. Cost Structure")
    add("")
    fixed_items = results["fixed_cost_items"]
    lines += _md_table(
        ["Fixed cost item", "Monthly amount"],
        [[name, _money(float(value))] for name, value in fixed_items.items()]
        + [["Total fixed costs", _money(fixed)]],
    )
    add("")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Monthly revenue", _money(revenue)],
            ["Monthly variable costs", _money(float(results["monthly_variable_costs"]))],
            ["Variable cost ratio", _pct(float(results["variable_cost_ratio"]))],
            ["Contribution per order", _money(contribution)],
        ],
    )
    add("")
    tiers = results.get("applied_cost_tiers", [])
    add("Applied cost tiers:")
    add("")
    if tiers:
        for tier in tiers:
            add(f"- {tier}")
    else:
        add("- None at the forecast order volume.")
    add("")
    category_rows = [
        [name, _pct(share), _money(unit)]
        for name, share, unit in results.get("category_contribution", [])
    ]
    if category_rows:
        add("Unit contribution by category:")
        add("")
        lines += _md_table(["Category", "Share", "Unit contribution"], category_rows)
        add("")

    add("## 6. Break-even Analysis")
    add("")
    safety = (orders - break_even) / orders if orders > 0 and math.isfinite(break_even) else float("nan")
    lines += _md_table(
        ["Metric", "Value"],
        [
            ["Break-even orders per day", _orders(break_even)],
            ["Predicted orders per day", _orders(orders)],
            ["Safety margin", _pct(safety) if math.isfinite(safety) else "N/A"],
        ],
    )
    add("")
    add("Scenario analysis by daily order volume:")
    add("")
    variable_per_order = price - contribution
    scenario_rows = []
    for multiplier in SCENARIO_MULTIPLIERS:
        scenario_orders = orders * multiplier
        scenario_revenue = scenario_orders * DAYS_PER_MONTH * price
        scenario_cost = fixed + scenario_orders * DAYS_PER_MONTH * variable_per_order
        scenario_rows.append([
            f"{multiplier:.0%} of forecast",
            f"{scenario_orders:,.1f}",
            _money(scenario_revenue),
            _money(scenario_cost),
            _money(scenario_revenue - scenario_cost),
        ])
    lines += _md_table(
        ["Scenario", "Orders/day", "Monthly revenue", "Monthly total cost", "Monthly net profit"],
        scenario_rows,
    )
    add("")

    add("## 7. Sensitivity Ranking")
    add("")
    sensitivity = list(results["sensitivity_analysis"])
    lines += _md_table(
        ["Rank", "Factor", "Impact of +10% on monthly net profit"],
        [
            [rank, FACTOR_LABELS.get(name, name), f"{float(impact):,.2f}"]
            for rank, (name, impact) in enumerate(sensitivity, start=1)
        ],
    )
    add("")

    add("## 8. Key Profitability Factors")
    add("")
    add("Top factors by degree of impact, listed in parameter entry order:")
    add("")
    top = sorted(sensitivity, key=lambda pair: abs(float(pair[1])), reverse=True)[:KEY_FACTOR_COUNT]
    order_index = {name: i for i, name in enumerate(SENSITIVITY_FACTORS)}
    top_in_entry_order = sorted(top, key=lambda pair: order_index.get(pair[0], len(order_index)))
    lines += _md_table(
        ["Factor", "Impact of +10% on monthly net profit"],
        [[FACTOR_LABELS.get(name, name), f"{float(impact):,.2f}"] for name, impact in top_in_entry_order],
    )
    add("")

    add("## 9. Optimization Suggestions")
    add("")
    for index, suggestion in enumerate(results["suggestions"], start=1):
        add(f"{index}. {suggestion}")
    add("")

    add("## 10. Methodology and Assumptions")
    add("")
    add(
        "- Order forecast: exposure x in-store conversion x order conversion; subsidy effect follows "
        "a price elasticity model (demand change = elasticity x subsidy rate)."
    )
    add(
        "- Fluctuation curves: additive STL-style decomposition of a synthetic 8-week daily series."
    )
    add(
        "- Monthly figures assume 30 trading days; depreciation spreads the initial investment over 36 months."
    )
    add(
        "- Break-even chart for this report is saved separately as "
        f"`{project.name}_break_even_chart.png` in the evaluation directory."
    )
    add("")
    return "\n".join(lines)


def generate_md_report(project: Project, analysis_results: Dict[str, object]) -> str:
    """Write the break-even chart and a Markdown feasibility report.

    Args:
        project: the project being evaluated.
        analysis_results: output of analyze_costs_and_profits, optionally merged with
            the output of perform_sensitivity_analysis.

    Returns:
        Path (as string) of the written .md file.
    """
    if "sensitivity_analysis" in analysis_results and "suggestions" in analysis_results:
        sensitivity_part = {
            "suggestions": analysis_results["suggestions"],
            "sensitivity_analysis": analysis_results["sensitivity_analysis"],
        }
    else:
        sensitivity_part = perform_sensitivity_analysis(project, analysis_results)
    results = {**analysis_results, **sensitivity_part}
    prediction = predict_daily_orders(project)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    chart_path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    _plot_break_even(project, results, chart_path)

    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(_build_markdown(project, results, prediction), encoding="utf-8")
    return str(md_path)
