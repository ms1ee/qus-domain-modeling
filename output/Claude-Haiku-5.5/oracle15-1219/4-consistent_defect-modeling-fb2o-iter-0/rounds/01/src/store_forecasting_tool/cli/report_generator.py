"""Markdown feasibility report and break-even chart generation."""

from __future__ import annotations

import math
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from ..analysis.cost_analyzer import (  # noqa: E402
    DAYS_PER_MONTH,
    SENSITIVITY_FACTORS,
    build_break_even_curve,
    perform_sensitivity_analysis,
)
from ..analysis.prediction_engine import predict_daily_orders  # noqa: E402
from ..core.benchmarks import get_benchmark  # noqa: E402

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
KEY_FACTOR_COUNT = 5
BREAK_EVEN_SCENARIO_RATIOS = (0.5, 0.8, 1.0, 1.2, 1.5)


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _money(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def _save_break_even_chart(project, results: dict) -> Path:
    orders, profits = build_break_even_curve(results)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(orders, profits, color="tab:blue", label="Monthly net profit")
    ax.axhline(0.0, color="grey", linestyle="--", linewidth=1)

    break_even = results["break_even_daily_orders"]
    if _finite(break_even):
        ax.axvline(break_even, color="red", linestyle=":",
                   label=f"Break-even: {break_even:.1f} orders/day")
    predicted = results["predicted_daily_orders"]
    ax.axvline(predicted, color="green", linestyle="-.",
               label=f"Forecast: {predicted:.1f} orders/day")

    ax.set_xlabel("Average daily orders")
    ax.set_ylabel("Monthly net profit")
    ax.set_title(f"Break-even analysis: {project.name}")
    ax.legend()
    ax.grid(True, alpha=0.3)

    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    path = EVALUATION_DIR / f"{project.name}_break_even_chart.png"
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return path


def _render_markdown(project, results: dict, prediction: dict) -> str:
    out: list[str] = []
    add = out.append
    price = results["avg_item_price"]
    predicted = results["predicted_daily_orders"]
    revenue = results["monthly_revenue"]  # noqa: F841 (kept for clarity of the P&L)

    add(f"# Feasibility Analysis Report: {project.name}")
    add("")
    add(f"Generated at: {datetime.now().isoformat(timespec='seconds')}")
    add("")

    add("## 1. Store Profile")
    add("")
    add(_table(["Item", "Value"], [
        ["City", project.city],
        ["Area (region)", project.area],
        ["Business circle type", project.business_circle_type],
        ["Longitude", f"{project.longitude:.6f}"],
        ["Latitude", f"{project.latitude:.6f}"],
        ["Original average item price", _money(project.avg_item_price)],
        ["Daily customers (traffic)", f"{project.daily_customers:,.0f}"],
    ]))
    add("")

    add("## 2. Category Structure")
    add("")
    add(_table(["Category", "Proportion"],
               [[name, _pct(ratio)] for name, ratio in project.categories.items()]))
    add("")

    add("## 3. Order Volume Forecast")
    add("")
    add(_table(["Parameter", "Value"], [
        ["Exposure rate", _pct(prediction["exposure_rate"])],
        ["In-store conversion rate", _pct(prediction["in_store_conversion_rate"])],
        ["Order conversion rate", _pct(prediction["order_conversion_rate"])],
        ["Platform subsidy rate", _pct(prediction["subsidy_rate"])],
        ["Price elasticity coefficient", f"{prediction['price_elasticity']:.2f}"],
        ["Category influence factor", f"{prediction['category_influence_factor']:.2f}"],
        ["Subsidized customer unit price", _money(prediction["subsidized_unit_price"])],
        ["Average daily orders", f"{predicted:.1f}"],
    ]))
    add("")
    add("Order fluctuation curves (STL decomposition, daily orders by day type):")
    add("")
    curve_labels = {
        "weekday": "Weekday (Mon-Fri)",
        "weekend": "Weekend (Sat-Sun)",
        "holiday": "Holiday (Mon-Wed block)",
    }
    add(_table(["Period", "Daily orders"], [
        [curve_labels.get(key, key), ", ".join(f"{v:.1f}" for v in curve["values"])]
        for key, curve in prediction["fluctuation_curves"].items()
    ]))
    add("")

    add("## 4. Key Performance Indicators")
    add("")
    payback = results["payback_period_months"]
    add(_table(["KPI", "Value", "Industry benchmark"], [
        ["Average daily order volume", f"{predicted:.1f}", "-"],
        ["Customer unit price", _money(price), "-"],
        ["Gross profit margin", _pct(results["gross_profit_margin"]),
         _pct(get_benchmark("gross_profit_margin"))],
        ["Net profit (monthly)", _money(results["net_profit"]), "-"],
        ["Net profit margin", _pct(results["net_profit_margin"]),
         _pct(get_benchmark("net_profit_margin"))],
        ["Payback period (months)",
         f"{payback:.1f}" if _finite(payback) else "Not paid back",
         f"{get_benchmark('payback_period_months'):.0f}"],
    ]))
    add("")

    add("## 5. Cost Structure")
    add("")
    add("Fixed costs (monthly):")
    add("")
    fixed = results["fixed_cost_breakdown"]
    add(_table(["Item", "Amount"],
               [[k.replace("_", " ").capitalize(), _money(v)] for k, v in fixed.items()]
               + [["Total fixed costs", _money(results["monthly_fixed_costs"])]]))
    add("")
    add("Variable costs (monthly):")
    add("")
    variable = results["variable_cost_breakdown"]
    add(_table(["Item", "Amount"],
               [[k.replace("_", " ").capitalize(), _money(v)] for k, v in variable.items()]
               + [["Total variable costs", _money(results["monthly_variable_costs"])]]))
    add("")

    add("## 6. Contribution Margin")
    add("")
    add(f"Unit contribution per order: {_money(results['unit_contribution'])} "
        f"(contribution margin rate {_pct(results['contribution_margin_rate'])}).")
    add("")
    add(_table(["Category", "Unit contribution"],
               [[name, _money(value)] for name, value in results["category_contributions"].items()]))
    add("")

    add("## 7. Break-even Analysis")
    add("")
    break_even = results["break_even_daily_orders"]
    unit = results["unit_contribution"]
    fixed_total = results["monthly_fixed_costs"]
    if _finite(break_even) and predicted > 0:
        safety = (predicted - break_even) / predicted
        be_revenue = break_even * price * DAYS_PER_MONTH
        be_rows = [
            ["Break-even daily orders", f"{break_even:.1f}"],
            ["Forecast daily orders", f"{predicted:.1f}"],
            ["Safety margin over break-even", _pct(safety)],
            ["Break-even monthly revenue", _money(be_revenue)],
        ]
    else:
        be_rows = [
            ["Break-even daily orders", "Not reachable (unit contribution <= 0)"],
            ["Forecast daily orders", f"{predicted:.1f}"],
        ]
    add(_table(["Metric", "Value"], be_rows))
    add("")
    add("Break-even scenarios at different order volumes:")
    add("")
    scenario_rows = []
    for ratio in BREAK_EVEN_SCENARIO_RATIOS:
        orders = predicted * ratio
        scenario_profit = orders * unit * DAYS_PER_MONTH - fixed_total
        scenario_rows.append([
            f"{ratio:.0%}",
            f"{orders:.1f}",
            _money(orders * price * DAYS_PER_MONTH),
            _money(scenario_profit),
        ])
    add(_table(["Volume vs forecast", "Daily orders", "Monthly revenue", "Monthly net profit"],
               scenario_rows))
    add("")

    add("## 8. Sensitivity Ranking (by degree of impact)")
    add("")
    impacts = results["sensitivity_analysis"]
    ranked = sorted(impacts, key=lambda item: item[1], reverse=True)
    add(_table(["Rank", "Parameter", "Impact on net profit (per 10% change)"],
               [[i + 1, name, _pct(value)] for i, (name, value) in enumerate(ranked)]))
    add("")

    add("## 9. Key Profitability Factors")
    add("")
    add("The key factors below are the highest-impact parameters, listed in the fixed order in which "
        "the parameters are entered.")
    add("")
    top_names = {name for name, _ in ranked[:KEY_FACTOR_COUNT]}
    rank_of = {name: i + 1 for i, (name, _) in enumerate(ranked)}
    impact_of = dict(impacts)
    entry_rows = [
        [name, rank_of[name], _pct(impact_of[name])]
        for name in SENSITIVITY_FACTORS
        if name in top_names
    ]
    add(_table(["Parameter (entry order)", "Impact rank", "Impact on net profit"], entry_rows))
    add("")

    add("## 10. Improvement Suggestions")
    add("")
    add(_table(["No.", "Suggestion"],
               [[i, text] for i, text in enumerate(results["suggestions"], start=1)]))
    add("")

    return "\n".join(out)


def generate_md_report(project, analysis_results: dict) -> str:
    """Write the feasibility report as Markdown and the break-even chart as PNG.

    analysis_results is the analyze_costs_and_profits dict, optionally already merged
    with the perform_sensitivity_analysis keys. Returns the path of the written .md file.
    """
    results = dict(analysis_results)
    if "sensitivity_analysis" not in results or "suggestions" not in results:
        results.update(perform_sensitivity_analysis(project, results))

    prediction = predict_daily_orders(project)
    _save_break_even_chart(project, results)

    markdown = _render_markdown(project, results, prediction)
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVALUATION_DIR / f"{project.name}_feasibility_report.md"
    md_path.write_text(markdown, encoding="utf-8")
    return str(md_path)
